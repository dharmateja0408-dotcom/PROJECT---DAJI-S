import test from "node:test";
import assert from "node:assert/strict";
import { clearRegistration, normalizeOtp, otpCountdown, registrationPassword, rememberRegistration } from "../src/lib/otp.ts";

test("codes keep leading zeros and accept only six digits", () => {
  assert.equal(normalizeOtp("00a123456"), "001234");
});

test("code expiry and resend countdowns stop at zero", () => {
  assert.equal(otpCountdown(1000, 2000, 600), 599);
  assert.equal(otpCountdown(1000, 61000, 60), 0);
  assert.equal(otpCountdown(1000, 700000, 600), 0);
  assert.equal(otpCountdown(0, 2000, 60), 0);
});

test("registration password is scoped to its email and cleared after verification", () => {
  rememberRegistration("User@example.com", "test registration password");
  assert.equal(registrationPassword("user@example.com"), "test registration password");
  assert.equal(registrationPassword("other@example.com"), "");
  clearRegistration();
  assert.equal(registrationPassword("user@example.com"), "");
});
