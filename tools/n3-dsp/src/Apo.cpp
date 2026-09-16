#include "n3dsp/Apo.h"
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <locale>
#include <regex>
#include <set>
#include <sstream>

namespace n3dsp {
ImportError::ImportError(const std::string& file, size_t line, const std::string& reason)
    : std::runtime_error(file + ":" + std::to_string(line) + ": " + reason) {}
namespace {
std::string trim(const std::string& s) {
    const auto start = s.find_first_not_of(" \t\r\n");
    return start == std::string::npos ? "" : s.substr(start, s.find_last_not_of(" \t\r\n") - start + 1);
}
std::string upper(std::string s) {
    for (char& c : s) if (c >= 'a' && c <= 'z') c -= 'a' - 'A';
    return s;
}
std::string path(std::string name) {
    std::replace(name.begin(), name.end(), '\\', '/');
    if (name.empty() || name.front() == '/' || name.find(':') != std::string::npos || name.find('\0') != std::string::npos)
        throw std::invalid_argument("include must be relative to the selected directory");
    std::vector<std::string> parts;
    std::istringstream in(name);
    std::string part, result;
    while (std::getline(in, part, '/')) {
        if (part.empty() || part == ".") continue;
        if (part == "..") {
            if (parts.empty()) throw std::invalid_argument("include escapes the selected directory");
            parts.pop_back();
        } else parts.push_back(part);
    }
    for (const auto& component : parts) result += (result.empty() ? "" : "/") + component;
    if (result.empty()) throw std::invalid_argument("empty document path");
    return result;
}
double number(std::string text, bool frequency = false) {
    std::replace(text.begin(), text.end(), ',', '.');
    // APO/REW uses a final group of exactly 3 decimals as a frequency thousands group.
    std::istringstream in(text);
    in.imbue(std::locale::classic());
    double value;
    if (!(in >> value) || in.peek() != std::char_traits<char>::eof() || !std::isfinite(value))
        throw std::invalid_argument("invalid finite number: " + text);
    if (frequency && text.size() >= 5 && text[text.size() - 4] == '.' && text.find_first_of("eE") == std::string::npos) value *= 1000;
    return value;
}
const std::string n = "([-+0-9.,eE]+)";
Band filter(const std::string& text) {
    static const std::regex syntax("^(ON|OFF)\\s+([A-Z]+)(?:\\s+" + n + "\\s*DB)?\\s+FC\\s*" + n +
        "\\s*HZ(?:\\s+GAIN\\s*" + n + "\\s*DB)?(?:\\s+(Q|BW\\s+OCT)\\s*" + n + ")?$", std::regex::icase);
    std::smatch match;
    if (!std::regex_match(text, match, syntax))
        throw std::invalid_argument("expected ON/OFF TYPE [slope dB] Fc frequency Hz [Gain gain dB] [Q value | BW Oct value]");
    Band band;
    const auto type = upper(match[2]);
    const std::map<std::string, Type> types{{"PK", Type::Peak}, {"PEQ", Type::Peak},
        {"LS", Type::LowShelf}, {"LSC", Type::LowShelf}, {"HS", Type::HighShelf}, {"HSC", Type::HighShelf},
        {"LP", Type::LowPass}, {"LPQ", Type::LowPass}, {"HP", Type::HighPass}, {"HPQ", Type::HighPass},
        {"BP", Type::BandPass}, {"NO", Type::Notch}, {"AP", Type::AllPass}};
    const auto found = types.find(type);
    if (found == types.end()) throw std::invalid_argument("unsupported filter type: " + type);
    band.type = found->second;
    band.enabled = upper(match[1]) == "ON";
    band.hz = number(match[4], true);
    const bool shelf = band.type == Type::LowShelf || band.type == Type::HighShelf;
    const bool hasGain = match[5].matched, hasWidth = match[6].matched, hasSlope = match[3].matched;
    if ((shelf || band.type == Type::Peak) != hasGain)
        throw std::invalid_argument(shelf || band.type == Type::Peak ? "this filter requires Gain" : "Gain is unsupported for this filter");
    if (hasGain) band.gainDb = number(match[5]);
    if (hasSlope && (!shelf || hasWidth)) throw std::invalid_argument("shelf slope cannot be combined with Q/bandwidth");
    if (hasWidth) {
        band.widthKind = upper(match[6]) == "Q" ? Width::Q : Width::Octaves;
        band.width = number(match[7]);
        band.corner = shelf && type.back() != 'C';
    } else if (shelf) {
        band.widthKind = Width::Slope;
        band.width = hasSlope ? number(match[3]) / 12. : .9;
        band.corner = hasSlope && type.back() != 'C';
    } else {
        if (band.type == Type::Peak || band.type == Type::AllPass)
            throw std::invalid_argument("this filter requires Q or BW Oct");
        band.width = band.type == Type::Notch ? 30. : std::sqrt(.5);
    }
    return band;
}
struct Parser {
    Documents documents;
    std::set<std::string> stack;
    Preset preset;
    uint32_t rate;
    size_t expandedBytes = 0;
    void load(const std::string& name, unsigned selection = 3) {
        if (!stack.insert(name).second) throw ImportError(name, 0, "include cycle");
        if (stack.size() > 32) throw ImportError(name, 0, "include depth exceeds 32");
        const auto found = documents.find(name);
        if (found == documents.end()) throw ImportError(name, 0, "document is missing from the selection");
        expandedBytes += found->second.size();
        if (expandedBytes > 1024 * 1024) throw ImportError(name, 0, "expanded preset exceeds 1 MiB");
        std::istringstream input(found->second);
        input.imbue(std::locale::classic());
        std::string line;
        size_t lineNumber = 0;
        while (std::getline(input, line)) {
            ++lineNumber;
            if (lineNumber == 1 && line.compare(0, 3, "\xef\xbb\xbf") == 0) line.erase(0, 3);
            line = trim(line);
            if (line.empty() || line.front() == '#') continue;
            try {
                auto colon = line.find(':');
                if (colon == std::string::npos) throw std::invalid_argument("expected Command: parameters");
                auto key = upper(trim(line.substr(0, colon))), value = trim(line.substr(colon + 1));
                if (key == "INCLUDE") {
                    auto slash = name.rfind('/');
                    std::string relative = slash == std::string::npos ? "" : name.substr(0, slash + 1);
                    // Validate the include itself before joining (absolute paths are forbidden).
                    if (value.empty() || value.front() == '/' || value.front() == '\\' || value.find(':') != std::string::npos)
                        throw std::invalid_argument("include must be relative to the selected directory");
                    // Selection is scoped to each file in APO; child changes do not escape.
                    load(path(relative + value), selection);
                } else if (key == "CHANNEL") {
                    selection = 0;
                    std::istringstream words(upper(value));
                    std::string word;
                    while (words >> word) {
                        if (word == "ALL") selection |= 3;
                        else if (word == "L" || word == "1") selection |= 1;
                        else if (word == "R" || word == "2") selection |= 2;
                        else throw std::invalid_argument("only stereo channels L/R, 1/2 and all are supported: " + word);
                    }
                    if (!selection) throw std::invalid_argument("empty channel selection");
                } else if (key == "PREAMP") {
                    static const std::regex syntax("^" + n + "\\s*DB$", std::regex::icase);
                    std::smatch match;
                    if (!std::regex_match(value, match, syntax)) throw std::invalid_argument("expected Preamp: value dB");
                    const double db = number(match[1]);
                    for (size_t ch = 0; ch < 2; ++ch) if (selection & (1 << ch)) {
                        double total = preset.channels[ch].preampDb + db;
                        if (!std::isfinite(total) || std::abs(total) > 120) throw std::invalid_argument("accumulated preamp exceeds +/-120 dB");
                        preset.channels[ch].preampDb = total;
                    }
                } else if (std::regex_match(key, std::regex("FILTER(?:\\s+[0-9]+)?"))) {
                    Band band = filter(value);
                    coefficients(band, rate);
                    for (size_t ch = 0; ch < 2; ++ch) if (selection & (1 << ch)) {
                        if (preset.channels[ch].bands.size() == kBands) throw std::invalid_argument("more than 31 bands in channel " + std::string(ch ? "R" : "L"));
                        preset.channels[ch].bands.push_back(band);
                    }
                } else throw std::invalid_argument("unsupported processing command: " + key);
            } catch (const std::exception& error) { throw ImportError(name, lineNumber, error.what()); }
        }
        stack.erase(name);
    }
};
}
Preset importApo(const Documents& documents, const std::string& entry, uint32_t rate) {
    Parser parser;
    parser.rate = rate;
    size_t bytes = 0;
    if (documents.size() > 256) throw ImportError(entry, 0, "selection exceeds 256 documents");
    for (const auto& document : documents) {
        bytes += document.second.size();
        if (bytes > 1024 * 1024) throw ImportError(entry, 0, "selection exceeds 1 MiB");
        if (!parser.documents.emplace(path(document.first), document.second).second)
            throw ImportError(entry, 0, "ambiguous normalized document path");
    }
    parser.load(path(entry));
    prepare(parser.preset, rate);
    return parser.preset;
}
std::string exportApo(const Preset& preset) {
    std::ostringstream out;
    out.imbue(std::locale::classic());
    // Scientific notation avoids APO's decimal/thousands ambiguity for Fc.
    out << std::scientific << std::setprecision(17);
    out << "# N3 stereo preset. Automatic headroom and DSP bypass are separate settings.\n";
    for (size_t ch = 0; ch < 2; ++ch) {
        out << "Channel: " << (ch ? "R" : "L") << "\nPreamp: " << preset.channels[ch].preampDb << " dB\n";
        size_t index = 0;
        for (const auto& band : preset.channels[ch].bands) {
            out << "Filter " << ++index << ": " << (band.enabled ? "ON " : "OFF ");
            bool shelf = band.type == Type::LowShelf || band.type == Type::HighShelf;
            switch (band.type) {
            case Type::Peak: out << "PK"; break;
            case Type::LowShelf: out << (band.corner ? "LS" : "LSC"); break;
            case Type::HighShelf: out << (band.corner ? "HS" : "HSC"); break;
            case Type::LowPass: out << "LPQ"; break;
            case Type::HighPass: out << "HPQ"; break;
            case Type::BandPass: out << "BP"; break;
            case Type::Notch: out << "NO"; break;
            case Type::AllPass: out << "AP"; break;
            default: throw std::invalid_argument("unknown filter type");
            }
            if (band.widthKind == Width::Slope) out << ' ' << band.width * 12 << " dB";
            out << " Fc " << band.hz << " Hz";
            if (shelf || band.type == Type::Peak) out << " Gain " << band.gainDb << " dB";
            if (band.widthKind != Width::Slope) out << (band.widthKind == Width::Q ? " Q " : " BW Oct ") << band.width;
            out << '\n';
        }
    }
    return out.str();
}
} // namespace n3dsp
