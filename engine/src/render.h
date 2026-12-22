#pragma once
#include <json.hpp>

namespace daw {

/// Renders a graph of tracks and buses. Every requested export is written in the same pass.
nlohmann::json render(const nlohmann::json& request);

} // namespace daw
