import SwiftUI

/// iOS doesn't let apps delete other apps' data, so these are the steps
/// to do by hand, roughly ordered by how much space they usually free.
struct Tip: Identifiable {
    let id = UUID()
    let symbol: String
    let tint: Color
    let title: String
    let impact: String
    let steps: [String]
}

struct TipsView: View {
    private let tips: [Tip] = [
        Tip(
            symbol: "trash.slash",
            tint: .red,
            title: "Empty Recently Deleted",
            impact: "Frees everything you deleted in the last 30 days",
            steps: [
                "Open Photos and go to Albums.",
                "Scroll down to Recently Deleted and unlock it with Face ID.",
                "Tap Select, then Delete All.",
            ]
        ),
        Tip(
            symbol: "square.stack.3d.down.right",
            tint: .blue,
            title: "Find your biggest apps",
            impact: "Often several GB",
            steps: [
                "Open Settings › General › iPhone Storage.",
                "Apps are listed largest first. Tap one you rarely use.",
                "Tap Offload App to remove the app but keep its data, or Delete App to remove both.",
            ]
        ),
        Tip(
            symbol: "arrow.down.app",
            tint: .cyan,
            title: "Offload apps you don't use",
            impact: "Frees space automatically from now on",
            steps: [
                "Open Settings › Apps › App Store.",
                "Turn on Offload Unused Apps.",
                "Offloaded apps keep their icon and data, and re-download when you tap them.",
            ]
        ),
        Tip(
            symbol: "message",
            tint: .green,
            title: "Shrink Messages",
            impact: "Can be 1–10 GB of old photos and videos",
            steps: [
                "Open Settings › General › iPhone Storage › Messages.",
                "Tap Review Large Attachments and swipe left to delete big ones.",
                "Then go to Settings › Apps › Messages › Keep Messages and choose 1 Year.",
            ]
        ),
        Tip(
            symbol: "bubble.left.and.text.bubble.right",
            tint: .mint,
            title: "Clean WhatsApp and other chat apps",
            impact: "Chat apps save every photo and video they receive",
            steps: [
                "In WhatsApp, open Settings › Storage and Data › Manage Storage.",
                "Review Larger than 5 MB and Forwarded many times, and delete what you don't need.",
                "Turn off Media Auto-Download so new media isn't saved automatically.",
            ]
        ),
        Tip(
            symbol: "arrow.down.circle",
            tint: .purple,
            title: "Remove downloaded shows, music and podcasts",
            impact: "A single downloaded movie can be 1–4 GB",
            steps: [
                "In Netflix, Prime Video, Disney+ or YouTube, open Downloads and delete what you've watched.",
                "In Spotify or Apple Music, remove downloaded playlists you no longer play offline.",
                "Settings › Apps › Music › Optimize Storage removes songs you haven't played in a while.",
                "Settings › Apps › Podcasts: turn on Remove Played Downloads.",
            ]
        ),
        Tip(
            symbol: "icloud",
            tint: .indigo,
            title: "Optimize Photos storage",
            impact: "Keeps small copies on the iPhone, full ones in iCloud",
            steps: [
                "Needs iCloud Photos turned on.",
                "Open Settings › Apps › Photos.",
                "Choose Optimize iPhone Storage.",
            ]
        ),
        Tip(
            symbol: "folder",
            tint: .orange,
            title: "Clear old downloads in Files",
            impact: "Forgotten PDFs, videos and zip files",
            steps: [
                "Open the Files app and go to Browse › On My iPhone › Downloads.",
                "Sort by Size and delete what you don't need.",
                "Files › Recently Deleted keeps them for 30 days, so empty that too.",
            ]
        ),
        Tip(
            symbol: "safari",
            tint: .teal,
            title: "Clear Safari's cache",
            impact: "Usually a few hundred MB",
            steps: [
                "Open Settings › Apps › Safari.",
                "Tap Clear History and Website Data.",
                "This also signs you out of websites.",
            ]
        ),
    ]

    var body: some View {
        List {
            Section {
                Text("iOS keeps each app's data private, so Alpha can't clean other apps for you. These steps take a minute each and often free more space than photos do.")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets(top: 0, leading: 4, bottom: 0, trailing: 4))
            }
            ForEach(tips) { tip in
                Section {
                    DisclosureGroup {
                        VStack(alignment: .leading, spacing: 10) {
                            ForEach(Array(tip.steps.enumerated()), id: \.offset) { index, step in
                                HStack(alignment: .firstTextBaseline, spacing: 10) {
                                    Text("\(index + 1)")
                                        .font(.caption.bold())
                                        .foregroundStyle(.white)
                                        .frame(width: 20, height: 20)
                                        .background(tip.tint, in: Circle())
                                    Text(step)
                                        .font(.subheadline)
                                }
                            }
                        }
                        .padding(.vertical, 6)
                    } label: {
                        HStack(spacing: 14) {
                            IconTile(symbol: tip.symbol, tint: tip.tint)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(tip.title)
                                    .font(.headline)
                                Text(tip.impact)
                                    .font(.subheadline)
                                    .foregroundStyle(.secondary)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
        .listSectionSpacing(.compact)
        .navigationTitle("Free More Space")
        .navigationBarTitleDisplayMode(.inline)
    }
}

#Preview {
    NavigationStack { TipsView() }
}
