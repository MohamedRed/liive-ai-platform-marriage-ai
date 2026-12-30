package com.justmarriage.app

class AccountRemoval private constructor(private val project: String, private val owner: String) {
    fun allows(projectId: String, currentOwner: String) = projectId == project && owner == currentOwner

    companion object {
        fun enabled(project: String, configured: String) = project.isNotEmpty() && project == configured

        fun prepare(project: String, configured: String, owner: String, confirmed: Boolean): AccountRemoval? {
            if (!confirmed || owner.isBlank() || !enabled(project, configured)) return null
            return AccountRemoval(project, owner)
        }

        fun removed(kind: String) = kind == "identitytoolkit#DeleteAccountResponse"
    }
}
