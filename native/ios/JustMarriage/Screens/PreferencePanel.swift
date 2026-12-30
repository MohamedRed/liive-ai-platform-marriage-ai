import SwiftUI

@MainActor
struct PreferencePanel: View {
    let copy: ReviewLanguage
    let client: InterviewClient
    let account: InterviewAccount
    @State private var draft = PreferenceDraft()
    @State private var original: PreferenceDraft?
    @State private var work: Task<Void, Never>?
    @State private var pending: PreferenceChange?
    @State private var failed = false
    @State private var saved = false

    var body: some View {
        VStack(alignment: .leading, spacing: JMSpace.x4) {
            Text(copy.prefHeading).font(JMFont.sans(22, .bold))
            Text(copy.prefDetail)
            if original != nil {
                fields.disabled(work != nil || pending != nil)
                Button { save() } label: {
                    Text(copy.prefSave)
                        .font(JMFont.sans(16, .bold))
                        .multilineTextAlignment(.center)
                        .padding()
                        .frame(maxWidth: .infinity)
                        .background(JMColor.ink900)
                        .foregroundColor(JMColor.white)
                        .cornerRadius(10)
                }
                .disabled(work != nil || !draft.valid || draft == original)
                .opacity(draft.valid && draft != original ? 1 : 0.55)
                if draft == original && saved { Text(copy.prefSaved) }
            }
            if work != nil { ProgressView() }
            if failed { Text(pending == nil ? copy.networkUnavailable : copy.networkFailure) }
            Button(copy.prefReload, action: load).disabled(work != nil)
        }
        .onAppear { if original == nil { load() } }
        .onDisappear {
            work?.cancel()
            work = nil
            pending = nil
            original = nil
            draft = PreferenceDraft()
        }
    }

    private var fields: some View {
        VStack(alignment: .leading, spacing: JMSpace.x3) {
            Text(copy.prefBounds)
            number(copy.prefYoungest, $draft.youngest)
            number(copy.prefOldest, $draft.oldest)
            Text(copy.prefCity).font(JMFont.sans(16, .semibold))
            Picker(copy.prefCity, selection: $draft.home) {
                Text(copy.prefChoose).tag(Optional<PilotCity>.none)
                Text(copy.prefUppsala).tag(Optional(PilotCity.uppsala))
                Text(copy.prefStockholm).tag(Optional(PilotCity.stockholm))
            }
            .pickerStyle(.menu)
            number(copy.prefDistance, $draft.distance)
            Text(copy.prefRadius)
            if let home = draft.home {
                Text(copy.prefMoves)
                let destination = home.other == .uppsala ? copy.prefUppsala : copy.prefStockholm
                Toggle(copy.prefMove + " " + destination, isOn: $draft.relocate)
                Toggle(copy.prefIncoming, isOn: $draft.incoming)
            }
        }
    }

    private func number(_ label: String, _ value: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: JMSpace.x2) {
            Text(label).font(JMFont.sans(16, .semibold))
            TextField(label, text: value)
                .textFieldStyle(.roundedBorder)
                .keyboardType(.numberPad)
                .accessibilityLabel(label)
        }
    }

    private func load() {
        guard work == nil else { return }
        failed = false
        saved = false
        pending = nil
        original = nil
        work = Task {
            do {
                let current = try await client.preferences(token: account.idToken)
                try Task.checkCancellation()
                draft = current
                original = current
            } catch {
                guard !Task.isCancelled else { return }
                failed = true
            }
            work = nil
        }
    }

    private func save() {
        guard work == nil, let change = pending ?? draft.prepare() else { return }
        pending = change
        failed = false
        saved = false
        work = Task {
            do {
                try await client.savePreferences(token: account.idToken, change: change)
                try Task.checkCancellation()
                let updated = PreferenceDraft(change.updated)
                draft = updated
                original = updated
                pending = nil
                saved = true
            } catch {
                guard !Task.isCancelled else { return }
                failed = true
            }
            work = nil
        }
    }
}
