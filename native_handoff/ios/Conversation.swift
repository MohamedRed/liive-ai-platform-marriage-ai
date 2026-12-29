import Foundation

struct ConversationAddress: Encodable {
    let matchedUserId: String
    let revision: String
    let userId: String?

    var readOnly: Bool { userId != nil }
    var chatId: String { "marriage_chat_" + revision }

    func prepare(_ draft: String) -> OutgoingMessage? {
        let message = draft.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !readOnly, (1...2000).contains(message.utf16.count) else { return nil }
        return OutgoingMessage(matchedUserId: matchedUserId, revision: revision, message: message)
    }

    func accepts(_ page: ConversationPage) -> Bool {
        guard chatId == page.chatId, page.messages.count <= 50,
              Set(page.messages.map(\.id)).count == page.messages.count else { return false }
        return page.messages.allSatisfy {
            !$0.id.isEmpty && !$0.body.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty &&
                $0.body.utf16.count <= 2000
        }
    }
}

struct OutgoingMessage: Encodable {
    let matchedUserId: String
    let revision: String
    let message: String
    let idempotencyKey = UUID().uuidString.lowercased()

    struct Receipt: Decodable {
        let status: String
        let chatId: String
        let messageId: String
    }

    func accepts(_ receipt: Receipt) -> Bool {
        receipt.status == "sent" && receipt.chatId == "marriage_chat_" + revision &&
            receipt.messageId.wholeMatch(of: #/[0-9a-f]{64}/#) != nil
    }
}

struct ConversationPage: Decodable {
    struct Entry: Decodable, Identifiable {
        let id: String
        let body: String
        let fromParticipant: Bool
    }
    let chatId: String
    let messages: [Entry]
}
