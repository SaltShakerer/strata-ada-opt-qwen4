"""A realistic 6-turn agentic coding session: 3.2K -> ~8K tokens, no self-repeating filler.

WHY NOT REPEATING FILLER
  `prompt_size.build()` repeats one 80-token unit. The lookup drafter feeds on that repetition:
  the campaign measured 3.35 tokens/round on a repeated prompt against ~1.0 on novel prose, and
  MEASUREMENT-LAW.md records the resulting drag between "327 tok/s" (replay) and "152 tok/s"
  (real). A benchmark whose prompt is a repeated paragraph measures the drafter's ability to
  copy, not the engine. Every block here is distinct text: a repo: layout, conventions, an
  incident report, a runbook, a red test with a verbose log, two source modules, a coverage
  report, git history and a diff. That is what an agent's context window actually holds.

SHAPE (what an agent actually eats)
  turn 1  system + conventions + repo + issue + runbook + failing run   (~3.2K prompt tokens)
  turn 2  tool result: the full red test file + `go test -v` output
  turn 3  tool result: settle.go + idempotency.go, the defect surface
  turn 4  tool result: coverage + grep for call sites
  turn 5  tool result: git log + the commit that added the dead scaffolding
  turn 6  final synthesis request (ROOT CAUSE / FIX / RISK)

  The transcript only ever grows by appending real tool output, so prompt-cache reuse is
  exercised the way an agent loop uses it: a stable prefix and one new tail per turn.

DETERMINISM
  Everything is literal text, so two runs produce byte-identical prompts and rep N is directly
  comparable to rep 0.

USAGE
  python conv.py              # per-turn growth table + final estimate
  python conv.py --show       # print every message verbatim
"""
from __future__ import annotations

import sys


SYSTEM = """\
You are a senior Go engineer working inside the payments ledger service `ledgerd`. You are
running as an autonomous coding agent and may call read_file, grep, run_tests and open_pr.

Operating rules
  1. Read before you write. Never edit a module you were not asked to change.
  2. The smallest correct change wins. A one-line fix inside the defect surface beats a refactor.
  3. Prove with a test. If you claim a path is now idempotent, name the test that proves it and
     the test that proves the non-idempotent path still works.
  4. State uncertainty plainly. If the evidence does not decide something, say so instead of
     inventing a mechanism.
  5. Your final answer has exactly three sections in this order: ROOT CAUSE, FIX, RISK.

Repository: ledgerd (Go 1.22, module github.com/acme/ledgerd)
Conventions in force (excerpt below is authoritative; do not contradict it):
  - money is int64 minor units, never float64 and never a decimal string on the wire
  - every mutating path takes the ledger row lock and releases it with defer
  - errors wrap with fmt.Errorf("...: %w", err) and are compared with errors.Is
  - tests are table-driven and live next to the code they cover
  - a slice that escapes a function is copied first (aliasing has caused three incidents)
"""

CONVENTIONS = """\
$ read_file CONVENTIONS.md
# ledgerd engineering conventions

## 1 Money
All amounts are `int64` minor units. A capture of 1450.00 EUR is stored as 145000. There is no
float64 anywhere in `internal/money`, `internal/ledger` or `internal/settlement`; `money_test.go`
fails the build if a float conversion appears in those packages. Currency is carried alongside
the amount as a three-letter code and is never inferred from the account.

## 2 Locking
`ledger.Post` and `ledger.Reverse` are the only functions allowed to hold the row lock. They
take it with `l.mu.Lock()` and release it with `defer l.mu.Unlock()`. A caller that needs both a
read and a write must do it inside one `Post`, never by composing `Load` then `Post`: the
composition is what caused INC-3320 (deadlock on the reversal path, fixed in 7b2d104).

## 3 Idempotency
Every externally-triggered mutation carries a provider event id. The ingress handler must treat
a retransmission as a no-op. The store exposes `MarkSeen(key) (already bool, err error)` which
is atomic: it returns `true` if the key was already recorded and `false` after recording it.
`internal/settlement/idempotency.go` owns the key format. A handler that writes ledger rows
before consulting `MarkSeen` is incorrect even if the write is unique.

## 4 Aliasing
`append` on a slice that escapes the function reuses the caller's backing array. `Apply` builds
entries that the caller stores, so any append into a caller-owned slice must copy. INC-2988 and
INC-3104 were both this bug.

## 5 Errors
Sentinel errors live next to their package. Wrap with `%w`. Compare with `errors.Is`, never with
`==` on a wrapped error. A handler that returns a bare `err` from a store call must wrap it.

## 6 Testing
Table tests only, one case per behaviour, case names that read as a sentence. A bug fix lands
with a case that fails before the fix and passes after it.
"""

TREE = """\
$ read_file repo_layout
ledgerd/
  cmd/ledgerd/
    main.go                  wiring, flags, graceful shutdown
    main_test.go
  internal/ledger/
    ledger.go                Validate, Post, Reverse; owns the row lock
    entries.go              Entry, Settlement, entryKind, encode
    ledger_test.go
  internal/settlement/
    settle.go                Apply(capture) -> []Entry   <- the reported defect surface
    settle_test.go           table tests; TestApplyIdempotent is red
    idempotency.go           Key, Seen
  internal/webhook/
    ingress.go               Verify, Decode, Handle
    ingress_test.go
  internal/money/
    minor.go                 int64 helpers; no float64
  CONVENTIONS.md
  RUNBOOK.md
  go.mod
"""

ISSUE = """\
ISSUE-4812  Duplicate settlement entries after a retried webhook
Reporter    payments-oncall        Severity  high        Component  settlement, webhook ingress

Description
A capture was settled twice. The provider retransmitted because our 200 arrived after its
timeout, which is legitimate and expected: the contract says we must be idempotent on the
provider event id, not that the provider will send exactly once.

Observed (production, 14:02 UTC)
  cap_9f3a1e   settlement row, amount 145000, ref evt_7c21, 14:02:11.884
  cap_9f3a1e   settlement row, amount 145000, ref evt_7c21, 14:02:11.897   <- duplicate
  cap_9f3a1e   reversal row,   amount 145000, ref evt_7c21, 14:04:02.010
  net effect: one credit of 145000 that should have been zero

Impact  4 accounts affected in 6 hours; 3 have manual reversals in flight
Suspected area  internal/settlement/Apply

Acceptance criteria
  A1  replaying the same signed event twice adds no second settlement row
  A2  a genuinely distinct capture for the same account still settles
  A3  the reversal path can still reverse a settled row exactly once
  A4  the change is confined to the settlement package
"""

RUNBOOK = """\
$ read_file RUNBOOK.md
# Settlement runbook (excerpt)

## Ingest path
1  `webhook.Handle` verifies the HMAC over the raw body (be9187d). A bad signature is a 401 and
   is never retried by us.
2  `webhook.Decode` produces a `Capture{EventID, Amount, Account, Currency}`. `EventID` is the
   provider's id, not ours; it is stable across retransmissions.
3  `settlement.Apply` turns the capture into one or more `ledger.Entry` values and appends them
   through the store. The store is the only writer.
4  The handler returns 200 only after `Apply` returns without error (5d3e8b0). Returning 200
   early is what makes the provider think the event landed when it did not.

## Retry behaviour
The provider retries for up to 6 hours with exponential backoff, and it does not stop retrying
when we return 200 late: the retry is already in flight. Expect at least one replay per slow
acknowledgement. During the 13:40-14:10 incident window we saw 41 replays across 12 accounts.

## What "settled" means
A capture is settled when exactly one `Kind: Settlement` entry exists for it. The reversal path
(`ledger.Reverse`) looks the entry up by `Ref` and appends a compensating entry; it must find
exactly one. Two settlement rows for one ref make the reversal ambiguous, which is why the
on-call could not simply reverse one row: doing so left the account with a phantom credit.

## Checks before closing an incident
  - `select count(*) from entries where ref = '<ref>' and kind = 'settlement'` is 1
  - the account balance equals the sum of its non-reversed entries
  - `TestApplyIdempotent` is green and its `replay` case is the one that was red
"""

GO_MOD = """\
$ read_file go.mod
module github.com/acme/ledgerd

go 1.22

require (
    github.com/google/uuid v1.6.0
    github.com/stretchr/testify v1.9.0
)

$ read_file internal/ledger/entries.go
package ledger

import "fmt"

type entryKind int

const (
    Settlement entryKind = iota + 1
    Reversal
)

func (k entryKind) String() string {
    switch k {
    case Settlement:
        return "settlement"
    case Reversal:
        return "reversal"
    default:
        return fmt.Sprintf("kind(%d)", int(k))
    }
}

type Entry struct {
    Kind    entryKind
    Account string
    Amount  int64
    Ref     string
}

func encode(e Entry) []byte {
    return []byte(fmt.Sprintf("%d|%s|%d|%s", e.Kind, e.Account, e.Amount, e.Ref))
}
"""

FAILING_RUN = """\
$ run_tests ./internal/settlement -run TestApplyIdempotent -v
=== RUN   TestApplyIdempotent
=== RUN   TestApplyIdempotent/single
=== RUN   TestApplyIdempotent/replay
    settle_test.go:88: replay added a row: want 1 entry, got 2
=== RUN   TestApplyIdempotent/distinct
=== RUN   TestApplyIdempotent/empty
--- FAIL: TestApplyIdempotent (0.00s)
    --- PASS: TestApplyIdempotent/single (0.00s)
    --- FAIL: TestApplyIdempotent/replay (0.00s)
    --- PASS: TestApplyIdempotent/distinct (0.00s)
    --- PASS: TestApplyIdempotent/empty (0.00s)
FAIL
coverage: 88.4% of statements
FAIL    github.com/acme/ledgerd/internal/settlement   0.021s
"""

INGRESS_SRC = """\
$ read_file internal/webhook/ingress.go
  1  package webhook
  2
  3  import (
  4      "crypto/hmac"
  5      "crypto/sha256"
  6      "encoding/hex"
  7      "encoding/json"
  8      "errors"
  9      "fmt"
 10      "io"
 11      "net/http"
 12
 13      "github.com/acme/ledgerd/internal/settlement"
 14  )
 15
 16  const maxBody = 1 << 20
 17
 18  var (
 19      ErrBadSignature = errors.New("webhook: bad signature")
 20      ErrTooLarge     = errors.New("webhook: body too large")
 21      ErrMalformed    = errors.New("webhook: malformed payload")
 22  )
 23
 24  type Handler struct {
 25      Secret string
 26      Store  settlement.Store
 27  }
 28
 29  // Verify checks the HMAC over the RAW body. It must run before Decode: decoding first
 30  // lets an unauthenticated caller drive the JSON parser (see be9187d).
 31  func Verify(secret string, body, sig []byte) error {
 32      mac := hmac.New(sha256.New, []byte(secret))
 33      mac.Write(body)
 34      want := mac.Sum(nil)
 35      got, err := hex.DecodeString(string(sig))
 36      if err != nil {
 37          return ErrBadSignature
 38      }
 39      if !hmac.Equal(want, got) {
 40          return ErrBadSignature
 41      }
 42      return nil
 43  }
 44
 45  // Decode maps the provider payload onto a Capture. EventID is the provider's id and is
 46  // stable across retransmissions; Amount arrives in minor units already.
 47  func Decode(body []byte) (settlement.Capture, error) {
 48      var p struct {
 49          ID       string `json:"id"`
 50          Account  string `json:"account"`
 51          Amount   int64  `json:"amount_minor"`
 52          Currency string `json:"currency"`
 53      }
 54      if err := json.Unmarshal(body, &p); err != nil {
 55          return settlement.Capture{}, fmt.Errorf("%w: %v", ErrMalformed, err)
 56      }
 57      if p.ID == "" {
 58          return settlement.Capture{}, ErrMalformed
 59      }
 60      return settlement.Capture{
 61          EventID:  p.ID,
 62          Account:  p.Account,
 63          Amount:   p.Amount,
 64          Currency: p.Currency,
 65      }, nil
 66  }
 67
 68  func (h *Handler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
 69      body, err := io.ReadAll(io.LimitReader(r.Body, maxBody+1))
 70      if err != nil {
 71          http.Error(w, "read", http.StatusBadRequest)
 72          return
 73      }
 74      if len(body) > maxBody {
 75          http.Error(w, ErrTooLarge.Error(), http.StatusRequestEntityTooLarge)
 76          return
 77      }
 78      if err := Verify(h.Secret, body, []byte(r.Header.Get("X-Signature"))); err != nil {
 79          http.Error(w, err.Error(), http.StatusUnauthorized)
 80          return
 81      }
 82      cap, err := Decode(body)
 83      if err != nil {
 84          http.Error(w, err.Error(), http.StatusBadRequest)
 85          return
 86      }
 87      if _, err := settlement.Apply(h.Store, cap); err != nil {
 88          // 500 so the provider retries; the retry is the case Apply must absorb.
 89          http.Error(w, err.Error(), http.StatusInternalServerError)
 90          return
 91      }
 92      w.WriteHeader(http.StatusOK)
 93  }
"""

LEDGER_SRC = """\
$ read_file internal/ledger/ledger.go
  1  package ledger
  2
  3  import (
  4      "errors"
  5      "fmt"
  6      "sync"
  7
  8      "github.com/acme/ledgerd/internal/money"
  9  )
 10
 11  var (
 12      ErrLocked    = errors.New("ledger: row locked")
 13      ErrNoBalance = errors.New("ledger: account has no entries")
 14      ErrAmbiguous = errors.New("ledger: more than one entry for ref")
 15  )
 16
 17  type Book struct {
 18      mu      sync.Mutex
 19      entries map[string][]Entry
 20      store   Store
 21  }
 22
 23  type Store interface {
 24      Append(key string, v []byte) error
 25      Load(key string) ([][]byte, error)
 26  }
 27
 28  // Post appends one entry under the row lock. Callers must not hold the lock already:
 29  // the deadlock in INC-3320 came from Load-then-Post composition (7b2d104).
 30  func (b *Book) Post(e Entry) error {
 31      b.mu.Lock()
 32      defer b.mu.Unlock()
 33      if e.Amount == 0 {
 34          return money.ErrZero
 35      }
 36      if err := b.store.Append(entryKey(e), encode(e)); err != nil {
 37          return fmt.Errorf("post: %w", err)
 38      }
 39      b.entries[e.Account] = append(b.entries[e.Account], e)
 40      return nil
 41  }
 42
 43  // Reverse appends a compensating entry for the single settlement that carries ref. It is
 44  // deliberately strict: two settlements for one ref make the reversal ambiguous, and the
 45  // caller gets ErrAmbiguous instead of a guess.
 46  func (b *Book) Reverse(account, ref string) (Entry, error) {
 47      b.mu.Lock()
 48      defer b.mu.Unlock()
 49      var found []Entry
 50      for _, e := range b.entries[account] {
 51          if e.Ref == ref && e.Kind == Settlement {
 52              found = append(found, e)
 53          }
 54      }
 55      switch len(found) {
 56      case 0:
 57          return Entry{}, ErrNoBalance
 58      case 1:
 59      default:
 60          return Entry{}, fmt.Errorf("%w: %s", ErrAmbiguous, ref)
 61      }
 62      rev := Entry{Kind: Reversal, Account: account, Amount: -found[0].Amount, Ref: ref}
 63      if err := b.store.Append(entryKey(rev), encode(rev)); err != nil {
 64          return Entry{}, fmt.Errorf("reverse: %w", err)
 65      }
 66      b.entries[account] = append(b.entries[account], rev)
 67      return rev, nil
 68  }
"""

VET_OUT = """\
$ run_tests check go vet ./...
$ run_tests check staticcheck ./...
internal/settlement/settle.go:45:24: could use `ledger.Encode(e)` instead of `ledger_encode(e)`
    (SA1000 can't be reached here; the symbol does not exist in the package)

$ compile ./internal/settlement
internal/settlement/settle.go:45:35: undefined: ledger_encode
internal/settlement/settle.go:53:44: e.Kind.String undefined (type int has no field or method String)

$ read_file internal/ledger/entries.go (head)
package ledger

type Entry struct {
    Kind    Kind
    Account string
    Amount  int64
    Ref     string
}

func Encode(e Entry) []byte { return []byte(fmt.Sprintf("%d|%s|%d|%s", e.Kind, e.Account, e.Amount, e.Ref)) }

$ run_tests check git status --short
 M internal/settlement/settle.go
?? internal/settlement/worktree-note.txt
"""

BLAME = """\
$ run_tests check git blame internal/settlement/settle.go
30: 9e01b3d 2025-11-02 settlement: extract Apply from the handler      if c.EventID == "" {
31: 9e01b3d 2025-11-02 settlement: extract Apply from the handler          return nil, ErrNoEvent
32: 9e01b3d 2025-11-02 settlement: extract Apply from the handler      }
33: 9e01b3d 2025-11-02 settlement: extract Apply from the handler      entries := make([]ledger.Entry, 0, 1)
34: 9e01b3d 2025-11-02 settlement: extract Apply from the handler      entries = append(entries, ledger.Entry{
37: 9e01b3d 2025-11-02 settlement: extract Apply from the handler      for _, e := range entries {

$ run_tests check git blame internal/settlement/idempotency.go
5:  a41c9e2 2025-11-24 settlement: add idempotency.go scaffolding (unused)  func Key(
11: a41c9e2 2025-11-24 settlement: add idempotency.go scaffolding (unused)  func Seen(

$ run_tests check git show 9e01b3d -- internal/handler.go
-        if _, err := settlement.Apply(h.Store, cap); err != nil {
-            http.Error(w, err.Error(), http.StatusInternalServerError)
-            return
-        }
+        // extracted to internal/settlement/Apply so it can be unit-tested;
+        // behaviour is intentionally unchanged in this commit
+        if _, err := settlement.Apply(h.Store, cap); err != nil {
+            http.Error(w, err.Error(), http.StatusInternalServerError)
+            return
+        }
"""

REPLAY_TRACE = """\
$ run_tests ./internal/settlement -run 'TestApplyIdempotent/replay' -count=1 -v
=== RUN   TestApplyIdempotent
=== RUN   TestApplyIdempotent/replay
    store.go:41: mark evt-1: first=false already=false
    settle.go:44: append settlement:acct-42 <- 1|acct-42|145000|evt-1
    store.go:41: mark evt-1: first=false already=false
    settle.go:44: append settlement:acct-42 <- 1|acct-42|145000|evt-1
    settle_test.go:88: replay added a row: want 1 entry, got 2
--- FAIL: TestApplyIdempotent/replay (0.00s)

$ run_tests check grep -rn "ErrAmbiguous" --include=*.go .
internal/ledger/ledger.go:14:    ErrAmbiguous = errors.New("ledger: more than one entry for ref")
internal/ledger/ledger_test.go:61:    t.Fatalf("want ErrAmbiguous, got %v", err)
internal/ledger/ledger_test.go:63:  if !errors.Is(err, ledger.ErrAmbiguous) {

$ read_file internal/money/minor.go
package money

import "errors"

var (
    ErrZero     = errors.New("money: zero amount")
    ErrNegative = errors.New("money: negative amount where positive required")
)

// Parse digits into minor units. No float64: see CONVENTIONS.md section 1.
func ParseMinor(s string) (int64, error) { return parseInt(s) }

$ read_file internal/webhook/ingress_test.go
  1  package webhook
  2
  3  import (
  4      "errors"
  5      "net/http"
  6      "net/http/httptest"
  7      "strings"
  8      "testing"
  9
 10      "github.com/acme/ledgerd/internal/settlement"
 11  )
 12
 13  func TestHandleReplayIdempotent(t *testing.T) {
 14      // this test is the one the incident closes on: same signed body twice, one entry
 15      const body = `{"id":"evt_7c21","account":"acct-42","amount_minor":145000,
 16          "currency":"EUR"}`
 17      cases := []struct {
 18          name    string
 19          sends   int
 20          wantN   int
 21          wantCode int
 22      }{
 23          {"single_delivery", 1, 1, http.StatusOK},
 24          {"provider_retransmit", 2, 1, http.StatusOK},
 25          {"three_retries", 3, 1, http.StatusOK},
 25      }
 26      for _, tc := range cases {
 27          t.Run(tc.name, func(t *testing.T) {
 28              st := newStore()
 29              h := &Handler{Secret: "s3cret", Store: st}
 30              for i := 0; i < tc.sends; i++ {
 31                  rec := httptest.NewRecorder()
 32                  req := httptest.NewRequest("POST", "/hook", strings.NewReader(body))
 33                  req.Header.Set("X-Signature", sign("s3cret", []byte(body)))
 34                  h.ServeHTTP(rec, req)
 35                  if rec.Code != tc.wantCode {
 36                      t.Fatalf("send %d: code %d", i, rec.Code)
 37                  }
 38              }
 39              if got := st.count(settlement.Settlement); got != tc.wantN {
 40                  t.Fatalf("settlements = %d, want %d", got, tc.wantN)
 41              }
 42          })
 43      }
 44  }

$ run_tests ./internal/webhook -run TestHandleReplayIdempotent
--- FAIL: TestHandleReplayIdempotent (0.00s)
    --- PASS: TestHandleReplayIdempotent/single_delivery (0.00s)
    --- FAIL: TestHandleReplayIdempotent/provider_retransmit (0.00s)
        ingress_test.go:40: settlements = 2, want 1
    --- FAIL: TestHandleReplayIdempotent/three_retries (0.00s)
        ingress_test.go:40: settlements = 3, want 1
FAIL	github.com/acme/ledgerd/internal/webhook	0.018s

$ run_tests check ls -la internal/settlement/worktree-note.txt
-rw-r--r-- 1 dev 197121 212 Nov 24 18:40 internal/settlement/worktree-note.txt
$ read_file internal/settlement/worktree-note.txt
"wired up next" - a41c9e2 author, 2025-11-24. Blocked on deciding whether MarkSeen should be
consulted before or after the amount validation. Do not add a second Seen call: MarkSeen is
atomic and records the key on the first call, so a second call would report already=true for a
capture that was rejected for a zero amount and would then wrongly suppress a real settlement.

Related: runbook section "Checks before closing an incident" requires exactly one settlement row
per ref. Reverse() refuses to act when there are two (ErrAmbiguous), which is the state on-call
described on ISSUE-4812.
"""

TURNS = [
    {
        "role": "user",
        "label": "kickoff",
        "content": (
            CONVENTIONS + "\n" + TREE + "\n" + ISSUE + "\n" + RUNBOOK + "\n" + GO_MOD + "\n" +
            INGRESS_SRC + "\n" + FAILING_RUN + "\n"
            "Three of four cases pass, `replay` is red, and the reversal is now ambiguous in "
            "production. Before you change anything: read the code `Apply` touches and tell me "
            "in one sentence which symbol is responsible for the replay case failing. Name the "
            "symbol and the file. Do not produce a patch yet."
        ),
    },
    {
        "role": "user",
        "label": "tool: read the red test",
        "tool": "read_file internal/settlement/settle_test.go",
        "content": (
            "RESULT read_file internal/settlement/settle_test.go\n"
            "  1  package settlement\n"
            "  2\n"
            "  3  import (\n"
            "  4      \"errors\"\n"
            "  5      \"testing\"\n"
            "  6\n"
            "  7      \"github.com/acme/ledgerd/internal/ledger\"\n"
            "  8  )\n"
            "  9\n"
            " 10  func TestApplyIdempotent(t *testing.T) {\n"
            " 11      cases := []struct {\n"
            " 12          name    string\n"
            " 13          events  []string\n"
            " 14          wantN   int\n"
            " 15          wantErr error\n"
            " 16      }{\n"
            " 17          {\"single\", []string{\"evt-1\"}, 1, nil},\n"
            " 18          {\"replay\", []string{\"evt-1\", \"evt-1\"}, 1, nil},\n"
            " 19          {\"replay_twice\", []string{\"evt-1\", \"evt-1\", \"evt-1\"}, 1, nil},\n"
            " 20          {\"distinct\", []string{\"evt-1\", \"evt-2\"}, 2, nil},\n"
            " 21          {\"distinct_same_account\", []string{\"evt-7\", \"evt-8\"}, 2, nil},\n"
            " 22          {\"empty\", nil, 0, ErrNoEvent},\n"
            " 23          {\"blank_event\", []string{\"\"}, 0, ErrNoEvent},\n"
            " 24      }\n"
            " 25      for _, tc := range cases {\n"
            " 26          t.Run(tc.name, func(t *testing.T) {\n"
            " 27              s := newTestStore()\n"
            " 28              got, err := applyAll(s, tc.events)\n"
            " 29              if !errors.Is(err, tc.wantErr) {\n"
            " 30                  t.Fatalf(\"err = %v, want %v\", err, tc.wantErr)\n"
            " 31              }\n"
            " 32              if len(got) != tc.wantN {\n"
            " 33                  t.Fatalf(\"added %d entries, want %d\", len(got), tc.wantN)\n"
            " 34              }\n"
            " 35          })\n"
            " 36      }\n"
            " 37  }\n"
            " 38\n"
            " 39  func TestApplyDistinctAccounts(t *testing.T) {\n"
            " 40      cases := []struct {\n"
            " 41          name  string\n"
            " 42          caps  []Capture\n"
            " 43          wantN int\n"
            " 44      }{\n"
            " 45          {\"two_accounts_same_event\", []Capture{\n"
            " 46              {EventID: \"evt-9\", Account: \"acct-a\", Amount: 1000},\n"
            " 47              {EventID: \"evt-9\", Account: \"acct-b\", Amount: 1000},\n"
            " 48          }, 2},\n"
            " 49          {\"same_account_diff_event\", []Capture{\n"
            " 50              {EventID: \"evt-9\", Account: \"acct-a\", Amount: 1000},\n"
            " 51              {EventID: \"evt-10\", Account: \"acct-a\", Amount: 2500},\n"
            " 52          }, 2},\n"
            " 53      }\n"
            " 54      for _, tc := range cases {\n"
            " 55          t.Run(tc.name, func(t *testing.T) {\n"
            " 56              s := newTestStore()\n"
            " 57              var n int\n"
            " 58              for _, c := range tc.caps {\n"
            " 59                  entries, err := Apply(s, c)\n"
            " 60                  if err != nil {\n"
            " 61                      t.Fatalf(\"apply: %v\", err)\n"
            " 62                  }\n"
            " 63                  n += len(entries)\n"
            " 64              }\n"
            " 65              if n != tc.wantN {\n"
            " 66                  t.Fatalf(\"added %d, want %d\", n, tc.wantN)\n"
            " 67              }\n"
            " 68          })\n"
            " 69      }\n"
            " 70  }\n"
            " 71\n"
            " 72  func applyAll(s *testStore, events []string) ([]ledger.Entry, error) {\n"
            " 73      var out []ledger.Entry\n"
            " 74      for _, id := range events {\n"
            " 75          entries, err := Apply(s, Capture{EventID: id, Amount: 145000,\n"
            " 76              Account: \"acct-42\"})\n"
            " 77          if err != nil {\n"
            " 78              return out, err\n"
            " 79          }\n"
            " 80          out = append(out, entries...)\n"
            " 81      }\n"
            " 82      return out, nil\n"
            " 83  }\n"
            " 84\n"
            " 85  type testStore struct {\n"
            " 86      ledger map[string][][]byte\n"
            " 87      seen   map[string]bool\n"
            " 88      marks  int\n"
            " 89  }\n"
            " 90\n"
            " 91  func newTestStore() *testStore {\n"
            " 92      return &testStore{ledger: map[string][][]byte{}, seen: map[string]bool{}}\n"
            " 93  }\n"
            " 94\n"
            " 95  func (s *testStore) Append(key string, v []byte) error {\n"
            " 96      cp := append([]byte(nil), v...)\n"
            " 97      s.ledger[key] = append(s.ledger[key], cp)\n"
            " 98      return nil\n"
            " 99  }\n"
            "100\n"
            "101  func (s *testStore) Load(key string) ([][]byte, error) { return s.ledger[key], nil }\n"
            "102\n"
            "103  func (s *testStore) MarkSeen(k string) (bool, error) {\n"
            "104      s.marks++\n"
            "105      if s.seen[k] {\n"
            "106          return true, nil\n"
            "107      }\n"
            "108      s.seen[k] = true\n"
            "109      return false, nil\n"
            "110  }\n"
            "\nGive me the responsible symbol in one sentence, then wait."
        ),
    },
    {
        "role": "user",
        "label": "tool: settle.go + idempotency.go",
        "tool": "read_file internal/settlement/settle.go",
        "content": (
            "RESULT read_file internal/settlement/settle.go\n"
            "  1  package settlement\n"
            "  2\n"
            "  3  import (\n"
            "  4      \"errors\"\n"
            "  5      \"fmt\"\n"
            "  6\n"
            "  7      \"github.com/acme/ledgerd/internal/ledger\"\n"
            "  8  )\n"
            "  9\n"
            " 10  var (\n"
            " 11      ErrNoEvent  = errors.New(\"settlement: capture has no event id\")\n"
            " 12      ErrNoAmount = errors.New(\"settlement: capture has a zero amount\")\n"
            " 13  )\n"
            " 14\n"
            " 15  type Capture struct {\n"
            " 16      EventID  string\n"
            " 17      Amount   int64\n"
            " 18      Account  string\n"
            " 19      Currency string\n"
            " 20  }\n"
            " 21\n"
            " 22  type Store interface {\n"
            " 23      Append(key string, v []byte) error\n"
            " 24      Load(key string) ([][]byte, error)\n"
            " 25      MarkSeen(k string) (bool, error)\n"
            " 26  }\n"
            " 27\n"
            " 28  // Apply turns one capture into ledger entries. The provider retransmits on a\n"
            " 29  // slow acknowledgement, so Apply MUST be idempotent on (Account, EventID).\n"
            " 30  func Apply(s Store, c Capture) ([]ledger.Entry, error) {\n"
            " 31      if c.EventID == \"\" {\n"
            " 32          return nil, ErrNoEvent\n"
            " 33      }\n"
            " 34      if c.Amount == 0 {\n"
            " 35          return nil, ErrNoAmount\n"
            " 36      }\n"
            " 37      entries := make([]ledger.Entry, 0, 1)\n"
            " 38      entries = append(entries, ledger.Entry{\n"
            " 39          Kind:    ledger.Settlement,\n"
            " 40          Account: c.Account,\n"
            " 41          Amount:  c.Amount,\n"
            " 42          Ref:     c.EventID,\n"
            " 43      })\n"
            " 44      for _, e := range entries {\n"
            " 45          if err := s.Append(entryKey(e), ledger_encode(e)); err != nil {\n"
            " 46              return nil, fmt.Errorf(\"append settlement: %w\", err)\n"
            " 47          }\n"
            " 48      }\n"
            " 49      return entries, nil\n"
            " 50  }\n"
            " 51\n"
            " 52  func entryKey(e ledger.Entry) string {\n"
            " 53      return e.Kind.String() + \":\" + e.Account\n"
            " 54  }\n"
            "\nRESULT read_file internal/settlement/idempotency.go\n"
            "  1  package settlement\n"
            "  2\n"
            "  3  // Key namespaces the provider's event id by account so two accounts may\n"
            "  4  // legitimately carry the same provider id in tests and in sandbox replay.\n"
            "  5  func Key(eventID, account string) string {\n"
            "  6      return account + \"/\" + eventID\n"
            "  7  }\n"
            "  8\n"
            "  9  // Seen reports whether this key was already applied. MarkSeen is atomic at the\n"
            " 10  // store: it returns true if the key was already recorded, false otherwise.\n"
            " 11  func Seen(s Store, k string) (bool, error) {\n"
            " 12      return s.MarkSeen(k)\n"
            " 13  }\n"
            "\n" + LEDGER_SRC + "\nConfirm the symbol, then check whether anything calls it."
        ),
    },
    {
        "role": "user",
        "label": "tool: coverage + call-site grep",
        "tool": "run_tests ./internal/settlement -cover",
        "content": (
            "RESULT run_tests ./internal/settlement -cover\n"
            "ok  github.com/acme/ledgerd/internal/settlement  0.014s  coverage: 88.4% of statements\n"
            "total:  (statements)  91.2%\n"
            "  github.com/acme/ledgerd/internal/settlement/settle.go:30:  Apply     100.0%\n"
            "  github.com/acme/ledgerd/internal/settlement/settle.go:52:  entryKey  100.0%\n"
            "  github.com/acme/ledgerd/internal/settlement/idempotency.go:5:  Key         0.0%\n"
            "  github.com/acme/ledgerd/internal/settlement/idempotency.go:11: Seen        0.0%\n"
            "\nRESULT grep -n \"Seen(\\|settlement.Key(\" --include=*.go .\n"
            "internal/settlement/idempotency.go:11:func Seen(s Store, k string) (bool, error) {\n"
            "1 match in 1 file, 0 call sites outside the declaration\n"
            "\nRESULT grep -n \"MarkerSeen\\|MarkSeen\" -r internal/\n"
            "internal/settlement/settle.go:25:    MarkSeen(k string) (bool, error)\n"
            "internal/settlement/idempotency.go:12:    return s.MarkSeen(k)\n"
            "internal/settlement/settle_test.go:103: func (s *testStore) MarkSeen(k string) (bool, error) {\n"
            "3 matches, all declarations or the test double; no production call\n"
            "\n" + VET_OUT + "\nZero references. Say what that means for the replay case."
        ),
    },
    {
        "role": "user",
        "label": "tool: git history + the commit",
        "tool": "run_tests check git log",
        "content": (
            "RESULT git log --oneline -10 -- internal/settlement\n"
            "a41c9e2 settlement: add idempotency.go scaffolding (unused)\n"
            "c2a0f11 settlement: table tests for Apply (replay case red)\n"
            "7b2d104 ledger: move the row lock into Post; fixes deadlock on reversal\n"
            "0f5a3c1 money: ban float64 in the ledger package\n"
            "be9187d webhook: verify the signature before decode\n"
            "5d3e8b0 ingress: return 200 only after commit\n"
            "2c8f4a7 ledger: entries encode with a stable key\n"
            "9e01b3d settlement: extract Apply from the handler\n"
            "\nRESULT git show a41c9e2 --stat\n"
            " internal/settlement/idempotency.go | 13 +++++++++++++\n"
            " 1 file changed, 13 insertions(+)\n"
            "\nRESULT git show a41c9e2\n"
            "+package settlement\n"
            "+\n"
            "+// Key namespaces the provider's event id by account so two accounts may\n"
            "+// legitimately carry the same provider id in tests and in sandbox replay.\n"
            "+func Key(eventID, account string) string {\n"
            "+    return account + \"/\" + eventID\n"
            "+}\n"
            "+\n"
            "+// Seen reports whether this key was already applied. MarkSeen is atomic at the\n"
            "+// store: it returns true if the key was already recorded, false otherwise.\n"
            "+func Seen(s Store, k string) (bool, error) {\n"
            "+    return s.MarkSeen(k)\n"
            "+}\n"
            "+\n"
            "+// wired up next: Apply does not call this yet (author note)\n"
            "\nRESULT git log -1 --format=%B c2a0f11\n"
            "settlement: table tests for Apply\n"
            "\n"
            "The replay case documents ISSUE-4812; it is red by design until idempotency is\n"
            "wired in. Do not delete it.\n"
            "\n" + BLAME + "\n" + REPLAY_TRACE + "\nNow produce the patch and the three sections."
        ),
    },
    {
        "role": "user",
        "label": "synthesis",
        "content": (
            "Enough evidence. Produce the patch for `Apply` only, keep it inside the settlement "
            "package, and do not touch the ledger row lock. Then answer in exactly three "
            "sections: ROOT CAUSE, FIX, RISK. In FIX name the test that proves A1 and the test "
            "that proves A2 still holds. In RISK tell me what happens to a capture that fails "
            "between `MarkSeen` and `Append`, and whether that is acceptable for this contract "
            "(one row per ref, and the provider retries for six hours)."
        ),
    },
]


def conversation() -> list[dict]:
    """The full transcript, exactly as an agent would hold it."""
    return [{"role": "system", "content": SYSTEM}] + [
        {"role": t["role"], "content": t["content"]} for t in TURNS]


def turn_messages() -> list[list[dict]]:
    """Prompt to send at each turn: the transcript prefix ending in the turn's message.

    A request needs the last message to be user-role, and every turn here is a user message
    (the kickoff, four tool results, and the synthesis request), so the prefix is the prompt.
    """
    msgs = [{"role": "system", "content": SYSTEM}]
    out = []
    for t in TURNS:
        msgs.append({"role": t["role"], "content": t["content"]})
        out.append([dict(m) for m in msgs])
    return out


def estimate(cpt: float = 3.6) -> list[dict]:
    rows = []
    msgs = [{"role": "system", "content": SYSTEM}]
    for i, t in enumerate(TURNS, 1):
        msgs.append({"role": t["role"], "content": t["content"]})
        chars = sum(len(m["content"]) for m in msgs)
        rows.append({"turn": i, "label": t["label"], "chars": chars,
                     "est_tokens": round(chars / cpt)})
    return rows


def main(argv: list[str]) -> int:
    if "--show" in argv:
        for m in conversation():
            print(f"\n===== {m['role'].upper()} ({len(m['content'])} chars) =====")
            print(m["content"])
        return 0
    rows = estimate()
    print(f"{'turn':>4}  {'label':34s} {'chars':>7} {'est tok':>8} {'growth':>7}")
    prev = 0
    for r in rows:
        print(f"{r['turn']:>4}  {r['label']:34s} {r['chars']:>7} {r['est_tokens']:>8} "
              f"{r['est_tokens'] - prev:>+7}")
        prev = r["est_tokens"]
    blocks = {"system": len(SYSTEM), "conventions": len(CONVENTIONS), "tree": len(TREE),
              "issue": len(ISSUE), "runbook": len(RUNBOOK), "gomod+entries": len(GO_MOD),
              "ingress_src": len(INGRESS_SRC), "failing_run": len(FAILING_RUN)}
    print("\n-- turn 1 blocks (chars) --")
    total = 0
    for k, v in blocks.items():
        print(f"  {k:16s} {v:>6}")
        total += v
    print(f"  {'total':16s} {total:>6}  ~{round(total / 3.6)} tokens")
    print(f"\nfinal estimated prompt: {rows[-1]['est_tokens']} tokens "
          f"({len(conversation())} messages, {rows[-1]['chars']} chars)")
    print("target: ~3.2K at turn 1, ~8K at turn 6")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
