import SwiftUI

/// Canonical Phase 1 Phosphor Icons with `regular` (inactive) and `fill` (active) parity.
/// Matches `docs/design/README.md` (CalendarBlank, MapPin, CloudArrowUp, User, ShieldCheck, WarningDiamond).
public enum PhosphorIconKind: Equatable, Sendable {
    case calendarBlank
    case mapPin
    case cloudArrowUp
    case user
    case shieldCheck
    case warningDiamond
}

public struct PhosphorIconView: View {
    public let kind: PhosphorIconKind
    public let filled: Bool
    public let size: CGFloat

    public init(_ kind: PhosphorIconKind, filled: Bool = false, size: CGFloat = 22) {
        self.kind = kind
        self.filled = filled
        self.size = size
    }

    public var body: some View {
        Group {
            switch kind {
            case .calendarBlank:
                CalendarBlankIcon(filled: filled)
            case .mapPin:
                MapPinIcon(filled: filled)
            case .cloudArrowUp:
                CloudArrowUpIcon(filled: filled)
            case .user:
                UserIcon(filled: filled)
            case .shieldCheck:
                ShieldCheckIcon(filled: filled)
            case .warningDiamond:
                WarningDiamondIcon(filled: filled)
            }
        }
        .frame(width: size, height: size)
    }
}

private struct CalendarBlankIcon: View {
    let filled: Bool

    var body: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 24.0
            let strokeStyle = StrokeStyle(lineWidth: 1.75 * s, lineCap: .round, lineJoin: .round)

            if filled {
                var bodyPath = Path()
                bodyPath.addRoundedRect(in: CGRect(x: 4 * s, y: 5.5 * s, width: 16 * s, height: 14.5 * s), cornerSize: CGSize(width: 2 * s, height: 2 * s))
                bodyPath.addRect(CGRect(x: 7.2 * s, y: 3 * s, width: 1.6 * s, height: 3 * s))
                bodyPath.addRect(CGRect(x: 15.2 * s, y: 3 * s, width: 1.6 * s, height: 3 * s))
                context.fill(bodyPath, with: .foreground)

                var divider = Path()
                divider.move(to: CGPoint(x: 5.5 * s, y: 10.5 * s))
                divider.addLine(to: CGPoint(x: 18.5 * s, y: 10.5 * s))
                context.blendMode = .destinationOut
                context.stroke(divider, with: .foreground, lineWidth: 1.6 * s)
            } else {
                var path = Path()
                path.addRoundedRect(in: CGRect(x: 4 * s, y: 6 * s, width: 16 * s, height: 14 * s), cornerSize: CGSize(width: 1.5 * s, height: 1.5 * s))
                path.move(to: CGPoint(x: 8 * s, y: 3 * s))
                path.addLine(to: CGPoint(x: 8 * s, y: 6 * s))
                path.move(to: CGPoint(x: 16 * s, y: 3 * s))
                path.addLine(to: CGPoint(x: 16 * s, y: 6 * s))
                path.move(to: CGPoint(x: 4 * s, y: 10 * s))
                path.addLine(to: CGPoint(x: 20 * s, y: 10 * s))
                context.stroke(path, with: .foreground, style: strokeStyle)
            }
        }
    }
}

private struct MapPinIcon: View {
    let filled: Bool

    var body: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 24.0
            let strokeStyle = StrokeStyle(lineWidth: 1.75 * s, lineCap: .round, lineJoin: .round)

            var pin = Path()
            pin.move(to: CGPoint(x: 12 * s, y: 21 * s))
            pin.addCurve(to: CGPoint(x: 19 * s, y: 10 * s), control1: CGPoint(x: 12 * s, y: 21 * s), control2: CGPoint(x: 19 * s, y: 15.2 * s))
            pin.addCurve(to: CGPoint(x: 12 * s, y: 3 * s), control1: CGPoint(x: 19 * s, y: 6.13 * s), control2: CGPoint(x: 15.87 * s, y: 3 * s))
            pin.addCurve(to: CGPoint(x: 5 * s, y: 10 * s), control1: CGPoint(x: 8.13 * s, y: 3 * s), control2: CGPoint(x: 5 * s, y: 6.13 * s))
            pin.addCurve(to: CGPoint(x: 12 * s, y: 21 * s), control1: CGPoint(x: 5 * s, y: 15.2 * s), control2: CGPoint(x: 12 * s, y: 21 * s))
            pin.closeSubpath()

            let hole = Path(ellipseIn: CGRect(x: 9.4 * s, y: 7.4 * s, width: 5.2 * s, height: 5.2 * s))

            if filled {
                var combined = pin
                combined.addPath(hole)
                context.fill(combined, with: .foreground, style: FillStyle(eoFill: true))
            } else {
                context.stroke(pin, with: .foreground, style: strokeStyle)
                context.stroke(hole, with: .foreground, style: strokeStyle)
            }
        }
    }
}

private struct CloudArrowUpIcon: View {
    let filled: Bool

    var body: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 24.0
            let strokeStyle = StrokeStyle(lineWidth: 1.75 * s, lineCap: .round, lineJoin: .round)

            var cloud = Path()
            cloud.move(to: CGPoint(x: 6 * s, y: 18 * s))
            cloud.addLine(to: CGPoint(x: 17.5 * s, y: 18 * s))
            cloud.addCurve(to: CGPoint(x: 22 * s, y: 13.5 * s), control1: CGPoint(x: 19.99 * s, y: 18 * s), control2: CGPoint(x: 22 * s, y: 15.99 * s))
            cloud.addCurve(to: CGPoint(x: 18.17 * s, y: 9.06 * s), control1: CGPoint(x: 22 * s, y: 11.25 * s), control2: CGPoint(x: 20.34 * s, y: 9.39 * s))
            cloud.addCurve(to: CGPoint(x: 11.8 * s, y: 4 * s), control1: CGPoint(x: 17.48 * s, y: 6.17 * s), control2: CGPoint(x: 14.89 * s, y: 4 * s))
            cloud.addCurve(to: CGPoint(x: 5.31 * s, y: 10.13 * s), control1: CGPoint(x: 8.35 * s, y: 4 * s), control2: CGPoint(x: 5.5 * s, y: 6.72 * s))
            cloud.addCurve(to: CGPoint(x: 2 * s, y: 14.5 * s), control1: CGPoint(x: 3.43 * s, y: 10.67 * s), control2: CGPoint(x: 2 * s, y: 12.41 * s))
            cloud.addCurve(to: CGPoint(x: 6 * s, y: 18 * s), control1: CGPoint(x: 2 * s, y: 16.43 * s), control2: CGPoint(x: 3.57 * s, y: 18 * s))
            cloud.closeSubpath()

            var arrow = Path()
            arrow.move(to: CGPoint(x: 12 * s, y: 16.2 * s))
            arrow.addLine(to: CGPoint(x: 12 * s, y: 10.8 * s))
            arrow.move(to: CGPoint(x: 9.4 * s, y: 13.2 * s))
            arrow.addLine(to: CGPoint(x: 12 * s, y: 10.6 * s))
            arrow.addLine(to: CGPoint(x: 14.6 * s, y: 13.2 * s))

            if filled {
                context.fill(cloud, with: .foreground)
                context.blendMode = .destinationOut
                context.stroke(arrow, with: .foreground, style: strokeStyle)
            } else {
                context.stroke(cloud, with: .foreground, style: strokeStyle)
                context.stroke(arrow, with: .foreground, style: strokeStyle)
            }
        }
    }
}

private struct UserIcon: View {
    let filled: Bool

    var body: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 24.0
            let strokeStyle = StrokeStyle(lineWidth: 1.75 * s, lineCap: .round, lineJoin: .round)

            let head = Path(ellipseIn: CGRect(x: 8 * s, y: 4 * s, width: 8 * s, height: 8 * s))
            var shoulders = Path()
            shoulders.move(to: CGPoint(x: 4 * s, y: 20 * s))
            shoulders.addCurve(to: CGPoint(x: 12 * s, y: 14.5 * s), control1: CGPoint(x: 4.8 * s, y: 16.5 * s), control2: CGPoint(x: 8 * s, y: 14.5 * s))
            shoulders.addCurve(to: CGPoint(x: 20 * s, y: 20 * s), control1: CGPoint(x: 16 * s, y: 14.5 * s), control2: CGPoint(x: 19.2 * s, y: 16.5 * s))

            if filled {
                shoulders.closeSubpath()
                context.fill(head, with: .foreground)
                context.fill(shoulders, with: .foreground)
            } else {
                context.stroke(head, with: .foreground, style: strokeStyle)
                context.stroke(shoulders, with: .foreground, style: strokeStyle)
            }
        }
    }
}

private struct ShieldCheckIcon: View {
    let filled: Bool

    var body: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 24.0
            let strokeStyle = StrokeStyle(lineWidth: 1.75 * s, lineCap: .round, lineJoin: .round)

            var shield = Path()
            shield.move(to: CGPoint(x: 12 * s, y: 3 * s))
            shield.addLine(to: CGPoint(x: 19 * s, y: 6 * s))
            shield.addLine(to: CGPoint(x: 19 * s, y: 12 * s))
            shield.addCurve(to: CGPoint(x: 12 * s, y: 21 * s), control1: CGPoint(x: 19 * s, y: 16.5 * s), control2: CGPoint(x: 15.8 * s, y: 19.6 * s))
            shield.addCurve(to: CGPoint(x: 5 * s, y: 12 * s), control1: CGPoint(x: 8.2 * s, y: 19.6 * s), control2: CGPoint(x: 5 * s, y: 16.5 * s))
            shield.addLine(to: CGPoint(x: 5 * s, y: 6 * s))
            shield.closeSubpath()

            var check = Path()
            check.move(to: CGPoint(x: 9 * s, y: 12 * s))
            check.addLine(to: CGPoint(x: 11 * s, y: 14 * s))
            check.addLine(to: CGPoint(x: 15.5 * s, y: 9.5 * s))

            if filled {
                context.fill(shield, with: .foreground)
                context.blendMode = .destinationOut
                context.stroke(check, with: .foreground, style: strokeStyle)
            } else {
                context.stroke(shield, with: .foreground, style: strokeStyle)
                context.stroke(check, with: .foreground, style: strokeStyle)
            }
        }
    }
}

private struct WarningDiamondIcon: View {
    let filled: Bool

    var body: some View {
        Canvas { context, size in
            let s = min(size.width, size.height) / 24.0
            let strokeStyle = StrokeStyle(lineWidth: 1.75 * s, lineCap: .round, lineJoin: .round)

            var diamond = Path()
            diamond.move(to: CGPoint(x: 12 * s, y: 3 * s))
            diamond.addLine(to: CGPoint(x: 21 * s, y: 12 * s))
            diamond.addLine(to: CGPoint(x: 12 * s, y: 21 * s))
            diamond.addLine(to: CGPoint(x: 3 * s, y: 12 * s))
            diamond.closeSubpath()

            var bang = Path()
            bang.move(to: CGPoint(x: 12 * s, y: 8.5 * s))
            bang.addLine(to: CGPoint(x: 12 * s, y: 13 * s))
            let dot = Path(ellipseIn: CGRect(x: 11.1 * s, y: 15.1 * s, width: 1.8 * s, height: 1.8 * s))

            if filled {
                context.fill(diamond, with: .foreground)
                context.blendMode = .destinationOut
                context.stroke(bang, with: .foreground, style: strokeStyle)
                context.fill(dot, with: .foreground)
            } else {
                context.stroke(diamond, with: .foreground, style: strokeStyle)
                context.stroke(bang, with: .foreground, style: strokeStyle)
                context.fill(dot, with: .foreground)
            }
        }
    }
}
