"""

Connect to the ALREADY-deployed contract and verify the transfer of
record 1, without re-deploying or re-adding records.


"""

import os

from dotenv import load_dotenv
from web3 import Web3

from deploy_and_interact import build_client

load_dotenv()

TRANSFER_TX = "0x5ddc0fef035bb090880143db3372fa1e1057ce5c42436342a83ac75d430c93e4"


def main():
    contract_address = os.getenv("CONTRACT_ADDRESS", "")
    if not contract_address:
        print("[ERROR] Set CONTRACT_ADDRESS in your .env first.")
        return

    client = build_client(contract_address)

    # Check the pending transfer transaction status 
    print(f"\n[*] Checking transfer tx {TRANSFER_TX[:18]}…")
    try:
        receipt = client.w3.eth.get_transaction_receipt(TRANSFER_TX)
        status  = "SUCCESS " if receipt["status"] == 1 else "FAILED "
        print(f"    Status : {status}")
        print(f"    Block  : {receipt['blockNumber']}")
        print(f"    Gas    : {receipt['gasUsed']}")
    except Exception:
        print("    Transaction not yet mined (still pending). Try again shortly.")

    # Read current state 
    print(f"\n[*] Total records on contract: {client.get_total_records()}")
    client.print_record(1)
    client.print_record(2)

    # Confirm new owner of record 1 
    second = os.getenv("SECOND_PROVIDER_ADDRESS", "")
    rec1   = client.get_record(1)
    if second and rec1["providerAddress"].lower() == second.lower():
        print(f"\n[] Record 1 successfully transferred to {second}")
    else:
        print(f"\n[!] Record 1 still owned by {rec1['providerAddress']}")

    print()


if __name__ == "__main__":
    main()
