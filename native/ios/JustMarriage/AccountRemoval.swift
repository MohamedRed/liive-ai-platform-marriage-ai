struct AccountRemoval {
    private let project: String
    private let owner: String

    static func enabled(project: String, configured: String) -> Bool {
        !project.isEmpty && project == configured
    }

    init?(project: String, configured: String, owner: String, confirmed: Bool) {
        guard confirmed, !owner.isEmpty, Self.enabled(project: project, configured: configured) else { return nil }
        self.project = project
        self.owner = owner
    }

    func allows(projectId: String, currentOwner: String) -> Bool {
        project == projectId && owner == currentOwner
    }

    struct Readiness: Decodable { let projectId: String }
    struct Receipt: Decodable {
        let kind: String
        var removed: Bool { kind == "identitytoolkit#DeleteAccountResponse" }
    }
}
