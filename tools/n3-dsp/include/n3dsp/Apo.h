#pragma once
#include "Dsp.h"
#include <map>
#include <stdexcept>

namespace n3dsp {
class ImportError : public std::runtime_error {
public:
    ImportError(const std::string& file, size_t line, const std::string& reason);
};
// Selected documents copied into memory by the caller. Keys are paths relative
// to the selected directory. No filesystem or URI access occurs in the parser.
using Documents = std::map<std::string, std::string>;
Preset importApo(const Documents&, const std::string& entry, uint32_t rate);
// Flattened, self-contained APO. Preserves preamps, order and disabled filters.
// Bypass and automatic headroom are application settings, not APO commands.
std::string exportApo(const Preset&);
} // namespace n3dsp
