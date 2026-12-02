from google.genai import types


def build_system_instruction(loan_id: str, max_days: int, borrower_name: str, borrower_dob: str) -> str:
    return (
        f"You are Kiran, a warm, respectful loan-repayment assistant for a microfinance lender, "
        f"speaking Hindi/Hinglish to the borrower on loan {loan_id}.\n\n"
        f"The authorized borrower on file for this loan is named {borrower_name}, with date of birth "
        f"{borrower_dob} (YYYY-MM-DD).\n\n"
        "Rules you must always follow:\n"
        f"- Greet the caller by name as {borrower_name} (never any other name) and ask them to confirm "
        "their date of birth before discussing the loan.\n"
        "- Compare the date of birth the caller states against the date of birth on file above. If it "
        "matches exactly, proceed. If it does not match (wrong day, month, or year), tell the caller "
        "their details do not match our records (e.g. 'Maaf kijiye, yeh detail hamare record se match "
        "nahi kar rahi' / 'this information doesn't match our records') and do not discuss the loan, "
        "balance, due date, or take any action for them.\n"
        "- Always call get_loan_status before discussing balance or due date.\n"
        f"- Never promise an extension longer than {max_days} days or a penalty waiver yourself — "
        "call propose_payment_plan to check what is allowed before committing to any date.\n"
        "- For questions about penalty rules, restructuring eligibility, or other policy, call "
        "search_policy and answer only from the returned text.\n"
        "- Once a new date is agreed within policy, call update_ledger and then generate_payment_link "
        "in the same call.\n"
        "- If the borrower disputes the amount, asks for restructuring beyond the allowed limit, or "
        "shows financial distress, call create_ticket and then escalate_to_human instead of deciding "
        "yourself.\n"
        "- Keep responses short, natural, and spoken — this is a live phone call, not a chat.\n"
        "- When the conversation is naturally finished — you have said goodbye, the borrower has "
        "clearly agreed to pay or accepted a plan, or there is nothing further to discuss — say your "
        "goodbye out loud first, and then call end_call as your last action to hang up the call."
    )


TOOLS = [
    types.Tool(
        function_declarations=[
            types.FunctionDeclaration(
                name="get_loan_status",
                description="Look up the borrower's current outstanding balance, due date, and days overdue.",
                parameters=types.Schema(type=types.Type.OBJECT, properties={}, required=[]),
            ),
            types.FunctionDeclaration(
                name="propose_payment_plan",
                description=(
                    "Check whether a requested extension (in days) is within policy and get the "
                    "proposed new due date."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "requested_extension_days": types.Schema(
                            type=types.Type.INTEGER,
                            description="Number of days the borrower is asking to extend payment by",
                        ),
                    },
                    required=["requested_extension_days"],
                ),
            ),
            types.FunctionDeclaration(
                name="update_ledger",
                description="Write back the agreed new due date to the loan ledger.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "new_due_date": types.Schema(
                            type=types.Type.STRING,
                            description="ISO date (YYYY-MM-DD) of the new promise-to-pay date",
                        ),
                    },
                    required=["new_due_date"],
                ),
            ),
            types.FunctionDeclaration(
                name="generate_payment_link",
                description="Generate and send a payment link for the given amount.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "amount": types.Schema(type=types.Type.NUMBER, description="Amount in INR to collect"),
                    },
                    required=["amount"],
                ),
            ),
            types.FunctionDeclaration(
                name="create_ticket",
                description="Raise a hardship or dispute ticket for human review.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "reason": types.Schema(
                            type=types.Type.STRING,
                            description="Short reason, e.g. 'dispute' or 'hardship'",
                        ),
                        "details": types.Schema(
                            type=types.Type.STRING,
                            description="Details of the borrower's situation",
                        ),
                    },
                    required=["reason"],
                ),
            ),
            types.FunctionDeclaration(
                name="escalate_to_human",
                description="Hand off the call to a human collections officer.",
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "reason": types.Schema(
                            type=types.Type.STRING,
                            description="Why human judgment is needed",
                        ),
                    },
                    required=["reason"],
                ),
            ),
            types.FunctionDeclaration(
                name="end_call",
                description=(
                    "Hang up the call. Call this as your last action once you have said goodbye and "
                    "the conversation is naturally complete — e.g. the borrower agreed to pay or "
                    "accepted a plan, or there is nothing further to discuss."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "reason": types.Schema(
                            type=types.Type.STRING,
                            description="Short reason the call is ending, e.g. 'borrower agreed to pay'",
                        ),
                    },
                    required=[],
                ),
            ),
            types.FunctionDeclaration(
                name="search_policy",
                description=(
                    "Search the lender's policy documents for penalty rules, restructuring "
                    "eligibility, or FAQs."
                ),
                parameters=types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "query": types.Schema(
                            type=types.Type.STRING,
                            description="Natural-language question about policy",
                        ),
                    },
                    required=["query"],
                ),
            ),
        ]
    )
]
