import Foundation

@main struct ReviewTest {
    static func main() throws {
        let row = InterviewAnswer(questionId: "Q1", question: "Fictional question", answer: "Old", revision: "legacy")
        var review = AnswerReview(edit: row, now: 1)
        precondition(review.confirm("  ", now: 1) == nil)
        precondition(review.confirm(String(repeating: "a", count: 2001), now: 2) == nil)
        precondition(review.confirm(String(repeating: "😀", count: 1001), now: 2) == nil)
        let payload = review.confirm("  Edited  ", now: 2)!
        let fields = try JSONSerialization.jsonObject(with: JSONEncoder().encode(payload)) as! NSDictionary
        precondition(fields == ["expectedRevision": "legacy", "source": "profile", "answer": "Edited",
                                "confirmed": true, "questionId": "Q1", "requestId": payload.requestId])
        precondition(review.confirm("Edited", now: 3) == nil)
        precondition(!review.finish(success: false, receipt: nil))
        precondition(review.confirm("Changed", now: 4) == nil)
        precondition(review.confirm("Edited", now: 5)?.requestId == payload.requestId)
        precondition(!review.finish(success: true, receipt: "other"))
        precondition(review.confirm("Edited", now: 6)?.requestId == payload.requestId)
        precondition(review.finish(success: true, receipt: payload.requestId))
        precondition(review.confirm("Edited", now: 7) == nil)
        let proposal = VoiceProposal(sessionId: "session", requestId: "request", section: "family")
        func voice() -> AnswerReview {
            AnswerReview(question: "Fictional question", questionId: "Q2", revision: nil, proposal: proposal, now: 0)
        }
        var discarded = voice()
        discarded.discard()
        precondition(discarded.confirm("spoken yes", now: 1) == nil)
        var timeout = voice()
        precondition(timeout.confirm("Edited", now: 120) == nil)
        precondition(timeout.confirm("Edited", now: 1) == nil)
        var last = voice()
        let input = last.confirm("إجابة", now: 119.9)!
        let data = try JSONSerialization.jsonObject(with: JSONEncoder().encode(input)) as! NSDictionary
        precondition(data == ["source": "voice", "expectedRevision": NSNull(), "confirmed": true,
                             "questionId": "Q2", "question": "Fictional question", "section": "family",
                             "requestId": "request", "sessionId": "session", "answer": "إجابة"])
        last.discard()
        precondition(!last.finish(success: true, receipt: input.requestId))
        print("Swift answer review passed")
    }
}
