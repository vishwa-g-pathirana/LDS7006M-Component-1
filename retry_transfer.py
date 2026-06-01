"""

Replace the stuck transferRecord transaction by resending it with the SAME
nonce but a HIGHER gas price .

A replacement is only accepted by the network if it reuses the pending
nonce and offers a meaningfully higher gas price (here ~2x).


"""

import os

from dotenv import load_dotenv
from web3 import Web3

from deploy_and_interact import build_client

load_dotenv()

RECORD_ID = 1   # the record we are transferring


def main():
    contract_address = os.getenv("CONTRACT_ADDRESS", "")
    second_provider  = os.getenv("SECOND_PROVIDER_ADDRESS", "")
    if not contract_address or not second_provider:
        print("[ERROR] Set CONTRACT_ADDRESS and SECOND_PROVIDER_ADDRESS in .env.")
        return

    client = build_client(contract_address)
    w3     = client.w3
    acct   = client.account

    # The stuck tx used the 'latest' nonce; reuse it to REPLACE the tx.
    nonce = w3.eth.get_transaction_count(acct.address, "latest")
    # Bump gas price well above the current network rate.
    bumped_gas_price = int(w3.eth.gas_price * 2)

    print(f"[*] Replacing stuck tx using nonce {nonce} "
          f"@ gasPrice {bumped_gas_price} wei")

    fn = client.contract.functions.transferRecord(
        RECORD_ID,
        Web3.to_checksum_address(second_provider),
    )
    tx = fn.build_transaction({
        "from":     acct.address,
        "nonce":    nonce,
        "gas":      300_000,
        "gasPrice": bumped_gas_price,
    })

    signed  = w3.eth.account.sign_transaction(tx, acct.key)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print(f"[*] Replacement tx sent: {tx_hash.hex()}")
    print("[*] Waiting for confirmation (up to 300s)…")

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=300)
    status  = "SUCCESS " if receipt["status"] == 1 else "FAILED "
    print(f"[*] {status}  block={receipt['blockNumber']}  gas={receipt['gasUsed']}")

    # Confirm the new owner
    rec = client.get_record(RECORD_ID)
    client.print_record(RECORD_ID)
    if rec["providerAddress"].lower() == second_provider.lower():
        print(f"\n[✓] Record {RECORD_ID} transferred to {second_provider}\n")
    else:
        print(f"\n[!] Record {RECORD_ID} still owned by {rec['providerAddress']}\n")


if __name__ == "__main__":
    main()
