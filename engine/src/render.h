#pragma once
#include <json.hpp>

namespace daw {

class Playback;

/// Renders a graph of tracks and buses. Every requested export is written in the same pass.
/// With a playback, the first output is also heard, and rendering keeps pace with it.
nlohmann::json render(const nlohmann::json& request, Playback* playback = nullptr);

} // namespace daw
