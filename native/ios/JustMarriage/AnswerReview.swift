import Foundation

struct InterviewAnswer: Decodable, Identifiable {
    let questionId: String
    let question: String
    let answer: String
    let revision: String
    var section: String? = nil
    var id: String { questionId }
}

struct VoiceProposal {
    let sessionId: String
    let requestId: String
    let section: String
}

struct Confirmation: Encodable {
    let source: String
    let confirmed = true
    let questionId: String
    let requestId: String
    let answer: String
    let expectedRevision: String?
    let question: String?
    let sessionId: String?
    let section: String?

    enum CodingKeys: String, CodingKey {
        case source, confirmed, questionId, requestId, answer, expectedRevision, question, sessionId, section
    }

    func encode(to encoder: Encoder) throws {
        var row = encoder.container(keyedBy: CodingKeys.self)
        try row.encode(source, forKey: .source)
        try row.encode(confirmed, forKey: .confirmed)
        try row.encode(questionId, forKey: .questionId)
        try row.encode(requestId, forKey: .requestId)
        try row.encode(answer, forKey: .answer)
        try row.encode(expectedRevision, forKey: .expectedRevision)
        try row.encodeIfPresent(question, forKey: .question)
        try row.encodeIfPresent(sessionId, forKey: .sessionId)
        try row.encodeIfPresent(section, forKey: .section)
    }
}

struct AnswerReview {
    let question: String
    private let questionId: String
    private let revision: String?
    private let voice: VoiceProposal?
    private let started: TimeInterval
    private var closed = false
    private var pending: Confirmation?
    private var submitting = false

    init(edit row: InterviewAnswer, now: TimeInterval) {
        question = row.question
        questionId = row.questionId
        revision = row.revision
        voice = nil
        started = now
    }

    init(question: String, questionId: String, revision: String?, proposal: VoiceProposal, now: TimeInterval) {
        self.question = question
        self.questionId = questionId
        self.revision = revision
        voice = proposal
        started = now
    }

    mutating func discard() {
        closed = true
        pending = nil
    }

    mutating func confirm(_ text: String, now: TimeInterval) -> Confirmation? {
        guard !closed, !submitting else { return nil }
        guard now >= started, now - started < 120 else {
            discard()
            return nil
        }
        let answer = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard (1...2000).contains(answer.utf16.count) else { return nil }
        if let pending {
            guard pending.answer == answer else { return nil }
            submitting = true
            return pending
        }
        let payload = Confirmation(
            source: voice == nil ? "profile" : "voice", questionId: questionId,
            requestId: voice?.requestId ?? UUID().uuidString.lowercased(),
            answer: answer, expectedRevision: revision,
            question: voice == nil ? nil : question, sessionId: voice?.sessionId, section: voice?.section
        )
        pending = payload
        submitting = true
        return payload
    }

    mutating func finish(success: Bool, receipt: String?) -> Bool {
        guard submitting, !closed else { return false }
        submitting = false
        guard success, let receipt, receipt == pending?.requestId else { return false }
        discard()
        return true
    }
}
