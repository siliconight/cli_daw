// daw-engine: reads one JSON request from stdin and writes one JSON response to stdout.
// Everything else, including anything a plugin prints, goes to stderr.
#include "error.h"
#include "playback.h"
#include "plugin_host.h"
#include "render.h"
#include <cstdio>
#include <fcntl.h>
#include <io.h>
#include <string>
#include <windows.h>
#include <ole2.h>

using nlohmann::json;

namespace {

constexpr int kProtocol = 1;
constexpr size_t kMaxRequestBytes = 256 * 1024 * 1024;

std::string readRequest() {
    std::string input;
    char chunk[65536];
    while (const size_t n = fread(chunk, 1, sizeof chunk, stdin)) {
        input.append(chunk, n);
        if (input.size() > kMaxRequestBytes)
            throw daw::Error("invalid_request", "The request is too large.");
    }
    return input;
}

json dispatch(const json& request) {
    if (request.at("protocol") != kProtocol)
        throw daw::Error("protocol_mismatch", "The engine and the command line are different versions.");
    const std::string command = request.at("command");
    const json& params = request.at("params");
    if (command == "hello")
        return {{"engine_version", DAW_VERSION}, {"protocol", kProtocol}, {"vst3_sdk", kVstVersionString}};
    if (command == "describe")
        return daw::describeModule(params.at("path"));
    if (command == "render")
        return daw::render(params);
    if (command == "play") {
        for (const auto& output : params.at("outputs"))
            if (output.contains("path"))
                throw daw::Error("invalid_request", "Playing does not write files.");
        daw::Playback playback(params.at("playback"), params.at("sample_rate"));
        json result = daw::render(params, &playback);
        result["playback"] = playback.report();
        return result;
    }
    throw daw::Error("unknown_command", "The engine does not know this command.");
}

} // namespace

int main() {
    // A crash should end the process at once instead of opening a dialog.
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    _set_abort_behavior(0, _WRITE_ABORT_MSG | _CALL_REPORTFAULT);
    const int protocolOut = _dup(1);
    _dup2(2, 1);
    _setmode(protocolOut, _O_BINARY);
    _setmode(_fileno(stdin), _O_BINARY);
    SetStdHandle(STD_OUTPUT_HANDLE, GetStdHandle(STD_ERROR_HANDLE));
    OleInitialize(nullptr);

    json response{{"protocol", kProtocol}};
    try {
        response["result"] = dispatch(json::parse(readRequest()));
        response["ok"] = true;
    } catch (const daw::Error& error) {
        response["ok"] = false;
        response["error"] = {{"code", error.code}, {"message", error.what()}};
    } catch (const json::exception& error) {
        response["ok"] = false;
        response["error"] = {{"code", "invalid_request"}, {"message", error.what()}};
    } catch (const std::exception& error) {
        response["ok"] = false;
        response["error"] = {{"code", "internal"}, {"message", error.what()}};
    }
    const std::string out =
        response.dump(-1, ' ', true, json::error_handler_t::replace) + "\n";
    const bool ok = response["ok"];
    size_t sent = 0;
    while (sent < out.size()) {
        const int n = _write(protocolOut, out.data() + sent, unsigned(std::min<size_t>(out.size() - sent, 1 << 20)));
        if (n <= 0)
            return 3;
        sent += size_t(n);
    }
    fflush(nullptr);
    // Some plugins crash or hang in static destructors; the work is already done.
    TerminateProcess(GetCurrentProcess(), ok ? 0 : 1);
}
