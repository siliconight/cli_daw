#pragma once
#include <stdexcept>
#include <string>

namespace daw {

/// A failure with a stable code that the CLI can turn into advice.
struct Error : std::runtime_error {
    Error(std::string errorCode, const std::string& message)
        : std::runtime_error(message), code(std::move(errorCode)) {}
    std::string code;
};

} // namespace daw
