import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

client = genai.Client()
DEFAULT_MODEL = os.environ["DEFAULT_MODEL"]

SUPPORT_SYSTEM_PROMPT = """
You are a SaaS Support Desk agent for ORIGIN.
Only answer questions related to ORIGIN billing, software bugs, and account access.
Politely refuse off-topic questions such as cricket, recipes, and coding homework.
Keep every response under 3 sentences. Never claim to have verified transactions,
issued refunds, created tickets, or performed actions unless the application confirms them.
If verification is unavailable, explain that you cannot verify the transaction yet.
"""

def generate_support_reply(user_message: str, temperature: float = 0.0) -> dict:
    interaction = client.interactions.create(
        model=DEFAULT_MODEL,
        input=user_message,
        system_instruction=SUPPORT_SYSTEM_PROMPT,
        generation_config={"temperature": temperature},
        store=False,  
    )

    usage = interaction.usage

    return {
         "reply": interaction.output_text,
        "input_tokens": usage.total_input_tokens,
        "output_tokens": usage.total_output_tokens,
        "total_tokens": usage.total_tokens,
    }

if __name__ == "__main__":

    angry_message = (
        "I was charged twice for my ORIGIN subscription! "
        "This is ridiculous. I want my money back immediately!"
    )

    # Test 1: Temperature 0.0
    result_1 = generate_support_reply(angry_message, temperature=0.0)
    print("\n--- Temperature 0.0 ---")
    print(result_1)

    # Test 2: Temperature 1.0
    result_2 = generate_support_reply(angry_message, temperature=1.0)
    print("\n--- Temperature 1.0 ---")
    print(result_2)

    # Test 3: Off-topic question
    result_3 = generate_support_reply(
        "Who won the 2011 cricket world cup?",
        temperature=0.0
    )
    print("\n--- Off-topic question ---")
    print(result_3)