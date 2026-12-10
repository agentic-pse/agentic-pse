// Negative test: intentionally overflows vertical slide budget to verify
// `pse-deck.typ`'s compile-time overflow guard aborts with an actionable diagnostic.

#import "pse-deck.typ": *

#show: pse-deck.with(
  title: [Overflow Guard Negative Test],
  short-title: [PSE Overflow Test],
)

#pse-slide(
  title: "Intentional vertical overflow verification",
  takeaway: [This slide intentionally exceeds the available vertical content box so compilation must abort.],
  section: "Negative Test",
  has-visual: false,
)[
  - *Point 1:* Standard Beamer compiles overcrowded slides silently, clipping the bottom bullets behind the footer or pushing content off the page without returning a non-zero exit code.
  - *Point 2:* In Typst, `layout()` supplies the exact remaining height inside the slide content box before rendering.
  - *Point 3:* Calling `measure(width: avail.width, inner)` inside `context` computes the exact laid-out height of the takeaway and body content in points.
  - *Point 4:* Comparing measured height against available height inside `assert()` turns silent visual overflow into an immediate build failure with slide name and overflow amount.
  - *Point 5:* Adding further bullets here deliberately pushes the laid-out height past the 16:9 canvas budget.
  - *Point 6:* Extra bullet to guarantee a clear vertical overflow margin across all font metrics.
  - *Point 7:* Extra bullet confirming the compiler reports the exact excess height in points.
  - *Point 8:* Extra bullet ensuring no accidental fit if margins or line spacing change slightly.
  - *Point 9:* Overflow trigger bullet nine for deterministic negative-test failure.
  - *Point 10:* Overflow trigger bullet ten adding further vertical height beyond the footer boundary.
  - *Point 11:* Overflow trigger bullet eleven ensuring the assertion fails with a substantial point excess.
  - *Point 12:* Overflow trigger bullet twelve confirming compilation aborts before emitting a broken PDF.
  - *Point 13:* Overflow trigger bullet thirteen guaranteeing vertical overflow on 16:9 slides.
  - *Point 14:* Overflow trigger bullet fourteen pushing content past the 375.6pt content box limit.
  - *Point 15:* Overflow trigger bullet fifteen forcing the `assert(sz.height <= avail.height)` guard to abort.
  - *Point 16:* Overflow trigger bullet sixteen confirming the compiler prints the exact excess height in points.
  - *Point 17:* Overflow trigger bullet seventeen verifying zero broken PDF output is accepted by `build_pilot.py`.
  - *Point 18:* Final overflow trigger bullet eighteen.
]
