import SwiftUI

/// Thumb-zone 56pt slide-to-confirm control preventing accidental taps in outdoor field conditions.
/// Accessible via VoiceOver tap action as well as horizontal drag gesture.
public struct SlideToConfirmControl: View {
    @Environment(\.shiftPulsePalette) private var palette
    public let label: String
    public let enabled: Bool
    public let onConfirmed: () -> Void

    @State private var dragOffset: CGFloat = 0

    private let thumbSize: CGFloat = 48
    private let trackPadding: CGFloat = 4

    public init(
        label: String,
        enabled: Bool,
        onConfirmed: @escaping () -> Void
    ) {
        self.label = label
        self.enabled = enabled
        self.onConfirmed = onConfirmed
    }

    public var body: some View {
        GeometryReader { geometry in
            let maxOffset = max(1, geometry.size.width - thumbSize - trackPadding * 2)

            ZStack(alignment: .leading) {
                Capsule()
                    .fill(enabled ? palette.surfacePrimary : palette.mutedSurface)
                    .overlay(
                        Capsule()
                            .strokeBorder(
                                enabled ? palette.primary : palette.borderHairline,
                                lineWidth: enabled ? 1.5 : ShiftPulseDimens.hairlineWidth
                            )
                    )

                Text(label)
                    .font(ShiftPulseTypography.labelLarge)
                    .foregroundStyle(enabled ? palette.foreground : palette.mutedInk)
                    .lineLimit(1)
                    .frame(maxWidth: .infinity)
                    .padding(.leading, thumbSize * 0.5)

                Circle()
                    .fill(enabled ? palette.primary : palette.borderHairline)
                    .frame(width: thumbSize, height: thumbSize)
                    .overlay(
                        Text("→")
                            .font(ShiftPulseTypography.titleMedium)
                            .foregroundStyle(palette.primaryForeground)
                    )
                    .offset(x: trackPadding + dragOffset)
                    .gesture(
                        DragGesture(minimumDistance: 4)
                            .onChanged { value in
                                guard enabled else { return }
                                dragOffset = min(max(0, value.translation.width), maxOffset)
                            }
                            .onEnded { _ in
                                guard enabled else {
                                    dragOffset = 0
                                    return
                                }
                                if dragOffset >= maxOffset * 0.78 {
                                    withAnimation(.spring(response: 0.25, dampingFraction: 0.85)) {
                                        dragOffset = 0
                                    }
                                    onConfirmed()
                                } else {
                                    withAnimation(.spring(response: 0.25, dampingFraction: 0.85)) {
                                        dragOffset = 0
                                    }
                                }
                            }
                    )
            }
        }
        .frame(height: ShiftPulseDimens.primaryCtaHeight)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(label)
        .accessibilityAddTraits(.isButton)
        .accessibilityAction {
            if enabled {
                onConfirmed()
            }
        }
    }
}
