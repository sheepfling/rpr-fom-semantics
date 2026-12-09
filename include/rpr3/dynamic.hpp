#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <limits>
#include <span>
#include <string_view>
#include <variant>
#include <utility>
#include <vector>

namespace rpr3::dynamic {

enum class Error { unsupported, wrong_size, invalid_value, count_out_of_range, limit };
enum class Profile { strict_hla, rpr_aligned_u32 };

struct Value {
    using Sequence = std::vector<Value>;
    using Opaque = std::vector<std::byte>;
    std::variant<std::uint64_t, std::int64_t, float, double, Sequence, Opaque> data;
    friend bool operator==(const Value&, const Value&) = default;
};

namespace detail {
enum class Kind { scalar, fixed, counted, record, variant, extended };
struct Edge { std::size_t index; std::int64_t tag; };
struct Layout {
    std::string_view key;
    Kind kind;
    char code;
    std::size_t alignment;
    std::size_t low;
    std::size_t high;
    std::size_t first;
    std::size_t count;
    bool requires_rpr;
};
#include <rpr3/dynamic_data.inc>

constexpr std::size_t padding(std::size_t at, std::size_t alignment) noexcept {
    return (alignment - at % alignment) % alignment;
}

constexpr std::size_t width(char fmt) noexcept {
    if (fmt == 'B') return 1;
    if (fmt == 'H' || fmt == 'h') return 2;
    if (fmt == 'I' || fmt == 'i' || fmt == 'f') return 4;
    return 8;
}

constexpr bool signed_format(char fmt) noexcept { return fmt == 'h' || fmt == 'i' || fmt == 'q'; }

constexpr const Layout* lookup(std::string_view key) noexcept {
    const auto it = std::ranges::lower_bound(layouts, key, {}, &Layout::key);
    return it != std::end(layouts) && it->key == key ? it : nullptr;
}

constexpr const Layout* arm(const Layout& shape, const Value& discriminant) noexcept {
    for (std::size_t i = 1; i < shape.count; ++i) {
        const auto& e = edges[shape.first + i];
        if (const auto* val = std::get_if<std::int64_t>(&discriminant.data); val && *val == e.tag)
            return &layouts[e.index];
        if (const auto* val = std::get_if<std::uint64_t>(&discriminant.data);
            val && e.tag >= 0 && *val == static_cast<std::uint64_t>(e.tag))
            return &layouts[e.index];
    }
    return nullptr;
}

class Reader {
public:
    explicit Reader(std::span<const std::byte> bytes, std::size_t budget)
        : in(bytes), remaining_nodes(budget) {}

    [[nodiscard]] std::expected<Value, Error> next(const Layout& shape) {
        if (remaining_nodes == 0) return std::unexpected{Error::limit};
        --remaining_nodes;
        auto start = pos;
        if (shape.kind == Kind::scalar) {
            const auto n = width(shape.code);
            const auto raw = bits(n);
            if (!raw) return std::unexpected{raw.error()};
            if (shape.code == 'f') return Value{std::bit_cast<float>(static_cast<std::uint32_t>(*raw))};
            if (shape.code == 'd') return Value{std::bit_cast<double>(*raw)};
            if (signed_format(shape.code)) {
                if (n == 8) return Value{std::bit_cast<std::int64_t>(*raw)};
                const auto sign = std::uint64_t{1} << (n * 8 - 1);
                const auto extended = (*raw & sign) ? (*raw | (~std::uint64_t{0} << (n * 8))) : *raw;
                return Value{std::bit_cast<std::int64_t>(extended)};
            }
            return Value{*raw};
        }
        if (shape.kind == Kind::extended) return extended(shape, start);
        if (shape.kind == Kind::variant) {
            auto disc = next(layouts[edges[shape.first].index]);
            if (!disc) return std::unexpected{disc.error()};
            const auto* selected = arm(shape, *disc);
            Value::Sequence values{*disc};
            if (selected) {
                if (!skip(padding(pos - start, shape.low))) return std::unexpected{Error::wrong_size};
                auto child = next(*selected);
                if (!child) return std::unexpected{child.error()};
                values.push_back(std::move(*child));
            }
            return Value{std::move(values)};
        }

        auto count = shape.kind == Kind::record ? shape.count : shape.low;
        if (shape.kind == Kind::counted) {
            const auto raw = bits(4);
            if (!raw) return std::unexpected{raw.error()};
            if (*raw < shape.low || *raw > shape.high)
                return std::unexpected{Error::count_out_of_range};
            count = static_cast<std::size_t>(*raw);
        }
        if (count > remaining_nodes) return std::unexpected{Error::limit};
        Value::Sequence values;
        for (std::size_t i = 0; i < count; ++i) {
            const auto& child = layouts[edges[shape.first + (shape.kind == Kind::record ? i : 0)].index];
            if (!skip(padding(pos - start, child.alignment))) return std::unexpected{Error::wrong_size};
            auto value = next(child);
            if (!value) return std::unexpected{value.error()};
            values.push_back(std::move(*value));
        }
        return Value{std::move(values)};
    }

    [[nodiscard]] bool done() const noexcept { return pos == in.size(); }

private:
    [[nodiscard]] std::expected<Value, Error> extended(const Layout& shape, std::size_t start) {
        auto disc = next(layouts[edges[shape.first].index]);
        if (!disc) return std::unexpected{disc.error()};
        if (!skip(padding(pos - start, 4))) return std::unexpected{Error::wrong_size};
        const auto n = bits(4);
        if (!n) return std::unexpected{n.error()};
        if (!skip(padding(pos - start, shape.low))) return std::unexpected{Error::wrong_size};
        const auto begin = pos;
        if (*n > in.size() - begin || !skip(static_cast<std::size_t>(*n)))
            return std::unexpected{Error::wrong_size};
        const auto payload = in.subspan(begin, static_cast<std::size_t>(*n));
        const auto* selected = arm(shape, *disc);
        Value piece;
        if (selected) {
            Reader bounded(payload, remaining_nodes);
            auto decoded = bounded.next(*selected);
            if (!decoded) return std::unexpected{decoded.error()};
            if (!bounded.done()) return std::unexpected{Error::wrong_size};
            remaining_nodes = bounded.remaining_nodes;
            piece = std::move(*decoded);
        } else {
            if (remaining_nodes == 0) return std::unexpected{Error::limit};
            --remaining_nodes;
            piece = Value{Value::Opaque(payload.begin(), payload.end())};
        }
        Value::Sequence value;
        value.push_back(std::move(*disc));
        value.push_back(std::move(piece));
        return Value{std::move(value)};
    }

    [[nodiscard]] bool skip(std::size_t n) noexcept {
        if (n > in.size() - pos) return false;
        pos += n;
        return true;
    }
    [[nodiscard]] std::expected<std::uint64_t, Error> bits(std::size_t n) noexcept {
        const auto start = pos;
        if (!skip(n)) return std::unexpected{Error::wrong_size};
        std::uint64_t result = 0;
        for (const auto octet : in.subspan(start, n))
            result = (result << 8) | std::to_integer<unsigned>(octet);
        return result;
    }
    std::span<const std::byte> in;
    std::size_t remaining_nodes;
    std::size_t pos = 0;
};

class Writer {
public:
    explicit Writer(std::size_t budget) : remaining_nodes(budget) {}

    [[nodiscard]] std::expected<void, Error> next(const Layout& shape, const Value& value) {
        if (remaining_nodes == 0) return std::unexpected{Error::limit};
        --remaining_nodes;
        const auto start = out.size();
        if (shape.kind == Kind::scalar) return scalar(shape.code, value);
        const auto* items = std::get_if<Value::Sequence>(&value.data);
        if (!items) return std::unexpected{Error::invalid_value};
        if (shape.kind == Kind::extended) return extended(shape, *items, start);
        if (shape.kind == Kind::variant) {
            if (items->empty()) return std::unexpected{Error::invalid_value};
            auto status = next(layouts[edges[shape.first].index], (*items)[0]);
            if (!status) return status;
            const auto* selected = arm(shape, (*items)[0]);
            if (items->size() != (selected ? 2 : 1))
                return std::unexpected{Error::invalid_value};
            if (!selected) return {};
            pad(start, shape.low);
            return next(*selected, (*items)[1]);
        }
        if (shape.kind == Kind::record) {
            if (items->size() != shape.count) return std::unexpected{Error::invalid_value};
        } else {
            if (items->size() < shape.low || items->size() > shape.high)
                return std::unexpected{Error::count_out_of_range};
            if (shape.kind == Kind::counted) bits(items->size(), 4);
        }
        if (items->size() > remaining_nodes) return std::unexpected{Error::limit};
        for (std::size_t i = 0; i < items->size(); ++i) {
            const auto& child = layouts[edges[shape.first + (shape.kind == Kind::record ? i : 0)].index];
            pad(start, child.alignment);
            auto status = next(child, (*items)[i]);
            if (!status) return status;
        }
        return {};
    }

    std::vector<std::byte> out;

private:
    [[nodiscard]] std::expected<void, Error> extended(
        const Layout& shape, const Value::Sequence& values, std::size_t start) {
        if (values.size() != 2) return std::unexpected{Error::invalid_value};
        auto status = next(layouts[edges[shape.first].index], values[0]);
        if (!status) return status;
        pad(start, 4);
        const auto count_at = out.size();
        bits(0, 4);
        pad(start, shape.low);
        const auto begin = out.size();
        if (const auto* selected = arm(shape, values[0])) {
            status = next(*selected, values[1]);
            if (!status) return status;
        } else {
            const auto* opaque = std::get_if<Value::Opaque>(&values[1].data);
            if (!opaque) return std::unexpected{Error::invalid_value};
            if (opaque->size() > std::numeric_limits<std::uint32_t>::max())
                return std::unexpected{Error::count_out_of_range};
            if (remaining_nodes == 0) return std::unexpected{Error::limit};
            --remaining_nodes;
            out.insert(out.end(), opaque->begin(), opaque->end());
        }
        const auto n = out.size() - begin;
        if (n > std::numeric_limits<std::uint32_t>::max())
            return std::unexpected{Error::count_out_of_range};
        for (std::size_t i = 0; i < 4; ++i)
            out[count_at + i] = static_cast<std::byte>((n >> ((3 - i) * 8)) & 0xff);
        return {};
    }

    void pad(std::size_t start, std::size_t alignment) {
        out.insert(out.end(), padding(out.size() - start, alignment), std::byte{});
    }

    void bits(std::uint64_t value, std::size_t n) {
        for (std::size_t i = n; i != 0; --i)
            out.push_back(static_cast<std::byte>((value >> ((i - 1) * 8)) & 0xff));
    }

    [[nodiscard]] std::expected<void, Error> scalar(char code, const Value& value) {
        const auto n = width(code);
        if (code == 'f') {
            if (const auto* x = std::get_if<float>(&value.data)) {
                bits(std::bit_cast<std::uint32_t>(*x), n);
                return {};
            }
        } else if (code == 'd') {
            if (const auto* x = std::get_if<double>(&value.data)) {
                bits(std::bit_cast<std::uint64_t>(*x), n);
                return {};
            }
        } else if (signed_format(code)) {
            if (const auto* x = std::get_if<std::int64_t>(&value.data)) {
                if (n == 8) {
                    bits(std::bit_cast<std::uint64_t>(*x), n);
                    return {};
                }
                const auto bound = std::int64_t{1} << (n * 8 - 1);
                if (*x >= -bound && *x < bound) {
                    bits(std::bit_cast<std::uint64_t>(*x), n);
                    return {};
                }
            }
        } else if (const auto* x = std::get_if<std::uint64_t>(&value.data);
                   x && (n == 8 || (*x >> (n * 8)) == 0)) {
            bits(*x, n);
            return {};
        }
        return std::unexpected{Error::invalid_value};
    }

    std::size_t remaining_nodes;
};
} // namespace detail

[[nodiscard]] constexpr bool supports(
    std::string_view key, Profile profile = Profile::strict_hla) noexcept {
    const auto* shape = detail::lookup(key);
    return shape && (!shape->requires_rpr || profile == Profile::rpr_aligned_u32);
}

[[nodiscard]] inline std::expected<Value, Error> decode(
    std::string_view key, std::span<const std::byte> wire, std::size_t node_limit = 1'000'000,
    Profile profile = Profile::strict_hla) {
    const auto* shape = detail::lookup(key);
    if (!shape || (shape->requires_rpr && profile != Profile::rpr_aligned_u32))
        return std::unexpected{Error::unsupported};
    detail::Reader reader(wire, node_limit);
    auto result = reader.next(*shape);
    if (result && !reader.done()) return std::unexpected{Error::wrong_size};
    return result;
}

[[nodiscard]] inline std::expected<std::vector<std::byte>, Error> encode(
    std::string_view key, const Value& value, std::size_t node_limit = 1'000'000,
    Profile profile = Profile::strict_hla) {
    const auto* shape = detail::lookup(key);
    if (!shape || (shape->requires_rpr && profile != Profile::rpr_aligned_u32))
        return std::unexpected{Error::unsupported};
    detail::Writer writer(node_limit);
    auto result = writer.next(*shape, value);
    if (!result) return std::unexpected{result.error()};
    return std::move(writer.out);
}

} // namespace rpr3::dynamic
