import SwiftUI

/// Ring showing used vs. free space, with the part Alpha can free highlighted.
struct StorageCard: View {
    let storage: StorageInfo?
    let reclaimable: Int64

    var body: some View {
        Card {
            HStack(spacing: 20) {
                ring
                    .frame(width: 112, height: 112)
                VStack(alignment: .leading, spacing: 6) {
                    if let storage {
                        Text(Bytes.string(storage.available))
                            .font(.system(size: 30, weight: .bold, design: .rounded))
                        Text("free of \(Bytes.string(storage.total))")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                        legend(color: .accentColor, text: "\(Bytes.string(storage.used)) used")
                            .padding(.top, 6)
                        if reclaimable > 0 {
                            legend(color: .green, text: "\(Bytes.string(reclaimable)) Alpha can free")
                        }
                    } else {
                        Text("Storage")
                            .font(.title2.bold())
                        Text("Couldn't read storage info.")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
                Spacer(minLength: 0)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private var ring: some View {
        let total = Double(max(storage?.total ?? 1, 1))
        let usedFraction = storage?.usedFraction ?? 0
        let freeable = min(Double(reclaimable) / total, usedFraction)

        return ZStack {
            Circle()
                .stroke(Color(.tertiarySystemFill), lineWidth: 14)
            Circle()
                .trim(from: 0, to: usedFraction)
                .stroke(
                    AngularGradient(colors: [.accentColor.opacity(0.7), .accentColor], center: .center),
                    style: StrokeStyle(lineWidth: 14, lineCap: .round)
                )
                .rotationEffect(.degrees(-90))
            if freeable > 0.002 {
                Circle()
                    .trim(from: usedFraction - freeable, to: usedFraction)
                    .stroke(Color.green, style: StrokeStyle(lineWidth: 14, lineCap: .butt))
                    .rotationEffect(.degrees(-90))
            }
            VStack(spacing: 0) {
                Text(usedFraction, format: .percent.precision(.fractionLength(0)))
                    .font(.system(.title3, design: .rounded).bold())
                Text("used")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
        }
        .animation(.easeInOut(duration: 0.6), value: usedFraction)
        .animation(.easeInOut(duration: 0.6), value: freeable)
    }

    private func legend(color: Color, text: String) -> some View {
        HStack(spacing: 6) {
            Circle().fill(color).frame(width: 8, height: 8)
            Text(text)
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
    }
}
