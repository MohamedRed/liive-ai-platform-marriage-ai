package com.justmarriage.app

fun checkPhone() {
    val id = "1:123456:android:" + "a".repeat(24)
    fun configured(project: String = "demo-project", app: String = id) =
        PhonePolicy.configure("demo-project", project, app, "x".repeat(32))
    check(configured()?.sender == "123456")
    check(configured("") == null && configured("other-project") == null)
    check(configured(app = id.replace("android", "ios")) == null)
    check(configured(app = id + "/extra") == null)
    check(PhonePolicy.number("+1 (202) 555-0145") == "+12025550145")
    for (number in listOf("123", "+1202555", "+0000000000", "+1234567890123456", "+12025550145ext")) {
        check(PhonePolicy.number(number) == null)
    }
    check(PhonePolicy.validCode("001234"))
    for (code in listOf("12345", "1234567", "123 45", "12345a", "123456\n")) check(!PhonePolicy.validCode(code))
}
