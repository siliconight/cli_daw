#pragma once
#include <atomic>
#include <condition_variable>
#include <cstddef>
#include <exception>
#include <functional>
#include <mutex>
#include <thread>
#include <vector>
#include <xmmintrin.h>

namespace daw {

/// Runs independent jobs on a few threads. The calling thread works too.
class Workers {
public:
    explicit Workers(size_t threads) {
        for (size_t i = 1; i < threads; ++i)
            threads_.emplace_back([this, mode = _mm_getcsr()] {
                _mm_setcsr(mode); // the same rounding and flush-to-zero as the calling thread
                loop();
            });
    }
    ~Workers() {
        {
            std::lock_guard lock(mutex_);
            stopping_ = true;
        }
        wake_.notify_all();
        for (auto& thread : threads_)
            thread.join();
    }
    Workers(const Workers&) = delete;
    Workers& operator=(const Workers&) = delete;

    /// Calls job(0) to job(count - 1) and waits for all of them. If several fail, the first
    /// one in order is reported, so an error does not depend on timing.
    void run(size_t count, const std::function<void(size_t)>& job) {
        if (threads_.empty() || count < 2) {
            for (size_t i = 0; i < count; ++i)
                job(i);
            return;
        }
        {
            std::lock_guard lock(mutex_);
            job_ = &job;
            count_ = count;
            next_ = 0;
            errors_.assign(count, nullptr);
            busy_ = threads_.size();
            ++round_;
        }
        wake_.notify_all();
        work();
        std::unique_lock lock(mutex_);
        done_.wait(lock, [this] { return busy_ == 0; });
        for (const auto& error : errors_)
            if (error)
                std::rethrow_exception(error);
    }

private:
    void work() {
        for (size_t i; (i = next_.fetch_add(1)) < count_;) {
            try {
                (*job_)(i);
            } catch (...) {
                errors_[i] = std::current_exception();
            }
        }
    }
    void loop() {
        size_t seen = 0;
        for (;;) {
            {
                std::unique_lock lock(mutex_);
                wake_.wait(lock, [&] { return stopping_ || round_ != seen; });
                if (stopping_)
                    return;
                seen = round_;
            }
            work();
            std::lock_guard lock(mutex_);
            if (--busy_ == 0)
                done_.notify_one();
        }
    }

    std::vector<std::thread> threads_;
    std::mutex mutex_;
    std::condition_variable wake_, done_;
    const std::function<void(size_t)>* job_ = nullptr;
    std::atomic<size_t> next_{0};
    size_t count_ = 0, busy_ = 0, round_ = 0;
    bool stopping_ = false;
    std::vector<std::exception_ptr> errors_;
};

} // namespace daw
