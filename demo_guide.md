# Demo Guide
## Demo Objective
Demonstrate how the AI-powered assistant searches SEC Asset-Backed Securities (ABS)
prospectuses and answers natural-language questions using relevant deals, supporting
passages, and source citations.

## Advisor Provided Example Question

Given the deal from Toyota auto finance issued in April 2026, answer the question that 
Has legal title to the receivables been transferred via a true sale at each step?

The April 2026 Toyota deal is **Toyota Auto Receivables 2026-B Owner Trust** (filed
2026-04-08). The assistant recognizes a deal from its issuer and filing month, so the
question can name the deal the way Simon did. Ask it as one clean question; the full
wording above also finds the right deal, but its extra words pull summary pages and the
answer is weaker.

> For the Toyota deal issued in April 2026, has legal title to the receivables been
> transferred via a true sale at each step?

The answer is headed "Searched within Toyota Auto Receivables 2026-B Owner Trust", which
shows the assistant worked out which deal was meant. Naming the deal directly, as in
"Toyota 2026-B", works too.

Tested on 2026-12-01, the answer is cited from the "Sale and Assignment of Receivables"
section (p. 140). It traces the sale and assignment without recourse from TMCC to the
depositor and then to the issuing entity, and the pledge to the indenture trustee. It
notes that the passages never call the transfers a "true sale".

## Representative Demonstration Questions
### Collateral Ownership & True Sale
1. Has legal title to the receivables been transferred via a true sale at each step?
2. Are any receivable transfers conditional, delayed, or subject to post-closing perfection actions?

### Custody, Control & Perfection
1. Who holds the collateral and in what capacity?
2. How are documents custodied?
3. Are the files custodied in paper form?
4. Are the documents custodied using third-party software (eVault)?

###  Double-Pledging & Warehouse Risk
1. Is the collateral free and clear of liens?
2. Were any receivables pledged to warehouse lenders, and how is release verified?

###  Commingling & Cash Control
1. Where are collections initially deposited?
2. What happens to collections in a servicer bankruptcy?

### Amendments, Waivers & Control Rights
1. Which class is the Controlling Class, and can it waive defaults or amend economics without minority consent?

### Enforcement & Post-Default Realities
1. Who controls liquidation timing and method after default?


## Testing Procedure
1. Enter the question into the Streamlit application.
2. Review the retrieved prospectuses and deals.
3. Examine the generated answer.
4. Verify that supporting passages actually support the answer.
5. Check that citations refer to the correct SEC filings.
