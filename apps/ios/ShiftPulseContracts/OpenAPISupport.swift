import Foundation

// MARK: - OpenAPI Generator Swift5 Support Shim
//
// `scripts/generate-contracts.mjs` intentionally emits Swift Codable DTO models only
// (`--global-property models,modelDocs=false,modelTests=false`) with zero generated HTTP clients.
// This lightweight support file provides the minimal protocols, validation rule descriptors,
// and AnyCodable container referenced by those generated DTO structs with zero external dependencies.

public protocol JSONEncodable {
    func encodeToJSON() -> Any
}

public extension JSONEncodable where Self: Encodable {
    func encodeToJSON() -> Any {
        let encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .iso8601
        guard let data = try? encoder.encode(self),
              let object = try? JSONSerialization.jsonObject(with: data, options: [.fragmentsAllowed]) else {
            return [:]
        }
        return object
    }
}

public struct StringRule: Hashable, Sendable {
    public var minLength: Int?
    public var maxLength: Int?
    public var pattern: String?

    public init(minLength: Int?, maxLength: Int?, pattern: String?) {
        self.minLength = minLength
        self.maxLength = maxLength
        self.pattern = pattern
    }
}

public struct NumericRule<T: Numeric & Hashable>: Hashable {
    public var minimum: T?
    public var exclusiveMinimum: Bool
    public var maximum: T?
    public var exclusiveMaximum: Bool
    public var multipleOf: T?

    public init(
        minimum: T?,
        exclusiveMinimum: Bool,
        maximum: T?,
        exclusiveMaximum: Bool,
        multipleOf: T?
    ) {
        self.minimum = minimum
        self.exclusiveMinimum = exclusiveMinimum
        self.maximum = maximum
        self.exclusiveMaximum = exclusiveMaximum
        self.multipleOf = multipleOf
    }
}

public struct ArrayRule: Hashable, Sendable {
    public var minItems: Int?
    public var maxItems: Int?
    public var uniqueItems: Bool

    public init(minItems: Int?, maxItems: Int?, uniqueItems: Bool) {
        self.minItems = minItems
        self.maxItems = maxItems
        self.uniqueItems = uniqueItems
    }
}

/// Type-erased JSON value supporting `ProblemDetail.additionalProperties` and `ValidationError`.
public struct AnyCodable: Codable, Hashable, @unchecked Sendable {
    public let value: Any

    public init(_ value: Any?) {
        self.value = value ?? ()
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() {
            self.value = ()
        } else if let boolVal = try? container.decode(Bool.self) {
            self.value = boolVal
        } else if let intVal = try? container.decode(Int.self) {
            self.value = intVal
        } else if let doubleVal = try? container.decode(Double.self) {
            self.value = doubleVal
        } else if let stringVal = try? container.decode(String.self) {
            self.value = stringVal
        } else if let arrayVal = try? container.decode([AnyCodable].self) {
            self.value = arrayVal.map(\.value)
        } else if let dictVal = try? container.decode([String: AnyCodable].self) {
            self.value = dictVal.mapValues(\.value)
        } else {
            throw DecodingError.dataCorruptedError(
                in: container,
                debugDescription: "Unsupported JSON value in AnyCodable"
            )
        }
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch value {
        case is Void:
            try container.encodeNil()
        case let boolVal as Bool:
            try container.encode(boolVal)
        case let intVal as Int:
            try container.encode(intVal)
        case let doubleVal as Double:
            try container.encode(doubleVal)
        case let stringVal as String:
            try container.encode(stringVal)
        case let arrayVal as [Any]:
            try container.encode(arrayVal.map { AnyCodable($0) })
        case let dictVal as [String: Any]:
            try container.encode(dictVal.mapValues { AnyCodable($0) })
        default:
            try container.encodeNil()
        }
    }

    public static func == (lhs: AnyCodable, rhs: AnyCodable) -> Bool {
        switch (lhs.value, rhs.value) {
        case (is Void, is Void):
            return true
        case let (l as Bool, r as Bool):
            return l == r
        case let (l as Int, r as Int):
            return l == r
        case let (l as Double, r as Double):
            return l == r
        case let (l as String, r as String):
            return l == r
        case let (l as [Any], r as [Any]):
            return l.count == r.count && zip(l, r).allSatisfy { AnyCodable($0) == AnyCodable($1) }
        case let (l as [String: Any], r as [String: Any]):
            return l.count == r.count && l.allSatisfy { key, val in
                guard let other = r[key] else { return false }
                return AnyCodable(val) == AnyCodable(other)
            }
        default:
            return false
        }
    }

    public func hash(into hasher: inout Hasher) {
        switch value {
        case let boolVal as Bool:
            hasher.combine(boolVal)
        case let intVal as Int:
            hasher.combine(intVal)
        case let doubleVal as Double:
            hasher.combine(doubleVal)
        case let stringVal as String:
            hasher.combine(stringVal)
        default:
            hasher.combine(0)
        }
    }
}

extension String: @retroactive CodingKey {
    public var stringValue: String { self }
    public init?(stringValue: String) { self = stringValue }
    public var intValue: Int? { nil }
    public init?(intValue: Int) { nil }
}

public extension KeyedEncodingContainer where Key: Hashable {
    mutating func encodeMap<T: Encodable>(_ pairs: [Key: T]) throws {
        for (key, value) in pairs {
            try encode(value, forKey: key)
        }
    }
}

public extension KeyedDecodingContainer where Key: Hashable {
    func decodeMap<T: Decodable>(
        _ type: T.Type,
        excludedKeys: Set<Key>
    ) throws -> [Key: T] {
        var map: [Key: T] = [:]
        for key in allKeys where !excludedKeys.contains(key) {
            map[key] = try decode(T.self, forKey: key)
        }
        return map
    }
}
