import WidgetKit
import SwiftUI

// WidgetKit rendering starter. The native host must write the shared JSON
// into the App Group container and register the matching App Group entitlement.
private struct MimbarWidgetState: Decodable {
    struct Prayer: Decodable {
        let date: String
        let source: String?
        let verified: Bool
        let times: [String: String?]
        let next: NextPrayer?
        let status: String
    }
    struct NextPrayer: Decodable {
        let name: String
        let time: String
        let epochSeconds: Double
    }
    struct DateInfo: Decodable { let gregorian: String; let hijri: String? }
    struct Shortcut: Decodable { let id: String; let label: String; let deepLink: URL }
    let schemaVersion: Int
    let locale: String
    let timezone: String
    let updatedAt: String
    let date: DateInfo
    let prayer: Prayer
    let shortcuts: [Shortcut]
}

private struct MimbarEntry: TimelineEntry {
    let date: Date
    let state: MimbarWidgetState?
}

private struct MimbarProvider: TimelineProvider {
    func placeholder(in context: Context) -> MimbarEntry { MimbarEntry(date: .now, state: nil) }
    func getSnapshot(in context: Context, completion: @escaping (MimbarEntry) -> Void) {
        completion(MimbarEntry(date: .now, state: loadState()))
    }
    func getTimeline(in context: Context, completion: @escaping (Timeline<MimbarEntry>) -> Void) {
        let entry = MimbarEntry(date: .now, state: loadState())
        // WidgetKit controls actual refresh timing; request a refresh in ~30 min.
        completion(Timeline(entries: [entry], policy: .after(.now.addingTimeInterval(30 * 60))))
    }
    private func loadState() -> MimbarWidgetState? {
        guard let url = FileManager.default.containerURL(forSecurityApplicationGroupIdentifier: "group.bn.defind.mimbar"),
              let data = try? Data(contentsOf: url.appendingPathComponent("widget-state.json")) else { return nil }
        return try? JSONDecoder().decode(MimbarWidgetState.self, from: data)
    }
}

struct MimbarDashboardView: View {
    let entry: MimbarEntry
    private let green = Color(red: 0.07, green: 0.24, blue: 0.18)
    private let gold = Color(red: 0.91, green: 0.82, blue: 0.59)

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("MIMBAR").font(.system(size: 17, weight: .black, design: .rounded))
                Spacer()
                Text("BRUNEI").font(.caption2.weight(.bold)).tracking(1.2)
            }
            if let state = entry.state {
                Text(state.date.hijri ?? state.date.gregorian).font(.caption)
                if state.prayer.status == "available", let next = state.prayer.next {
                    Text("SOLAT SETERUSNYA").font(.caption2.weight(.bold)).opacity(0.75)
                    Text(next.name).font(.title2.bold())
                    Text(next.time).font(.system(size: 30, weight: .bold, design: .rounded)).foregroundStyle(gold)
                    Text("Jadual rasmi MORA").font(.caption2).opacity(0.75)
                } else {
                    Text("Jadual rasmi tidak tersedia").font(.headline)
                    Text("Buka MIMBAR untuk semakan").font(.caption)
                }
                HStack(spacing: 12) {
                    shortcut("Kiblat", symbol: "location.north.circle", url: state.shortcuts.first { $0.id == "qibla" }?.deepLink)
                    shortcut("Radio", symbol: "dot.radiowaves.left.and.right", url: state.shortcuts.first { $0.id == "radio" }?.deepLink)
                    shortcut("Masjid", symbol: "building.2", url: state.shortcuts.first { $0.id == "mosque" }?.deepLink)
                    shortcut("Live", symbol: "mic", url: state.shortcuts.first { $0.id == "live" }?.deepLink)
                }
            } else {
                Text("Sediakan data widget melalui MIMBAR").font(.headline)
                Text("Buka aplikasi untuk menyegerakkan").font(.caption)
            }
            Spacer(minLength: 0)
        }
        .padding()
        .foregroundStyle(.white)
        .containerBackground(green.gradient, for: .widget)
    }

    @ViewBuilder private func shortcut(_ title: String, symbol: String, url: URL?) -> some View {
        if let url {
            Link(destination: url) {
                VStack(spacing: 3) {
                    Image(systemName: symbol).font(.system(size: 16, weight: .medium))
                    Text(title).font(.system(size: 9, weight: .semibold))
                }.frame(maxWidth: .infinity)
            }.tint(gold)
        }
    }
}

@main
struct MIMBARDashboardWidget: Widget {
    let kind = "MIMBARDashboardWidget"
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: kind, provider: MimbarProvider()) { entry in
            MimbarDashboardView(entry: entry)
        }
        .configurationDisplayName("MIMBAR Dashboard")
        .description("Prayer times and MIMBAR shortcuts in one widget.")
        .supportedFamilies([.systemMedium, .systemLarge])
    }
}
