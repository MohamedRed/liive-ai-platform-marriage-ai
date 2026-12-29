package com.justmarriage.app

fun checkSignupReferral() {
    val host = "signup.example.invalid"
    val code = "a9".repeat(24)
    val path = "/auth/firebase/sign-up#ref=$code"
    val valid = "https://$host$path"
    for (invalid in listOf("http://$host$path", "https://other.test$path", "https://user@$host$path",
        "https://$host:443$path", "https://$host/auth/firebase/sign-up?ref=$code",
        "$valid&next=1", "$valid#", valid.dropLast(1), valid.uppercase())) {
        check(SignupReferral.parse(invalid, host) == null)
    }
    check(SignupReferral.parse(valid, "") == null)
    for (fresh in listOf(true, false)) for (agree in listOf(true, false)) {
        val offer = checkNotNull(SignupReferral.parse(valid, host))
        val choice = offer.consume(fresh, agree)
        check((choice != null) == (fresh && agree))
        if (choice != null) check(choice == mapOf("code" to code, "consent" to true))
        check(offer.consume(true, true) == null)
    }
    val canceled = checkNotNull(SignupReferral.parse(valid, host))
    canceled.discard()
    check(canceled.consume(true, true) == null)
}
