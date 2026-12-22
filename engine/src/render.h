#pragma once
#include <json.hpp>

namespace daw {

/// Renders one instrument through a chain of effects to a new WAV file.
nlohmann::json render(const nlohmann::json& request);

} // namespace daw
