"""

Deploy PatientRecordContract to Sepolia and interact with it.

Design:
  ContractDeployer   – compiles and deploys the Solidity contract
  PatientRecordClient – wraps the deployed contract for easy interaction


"""

import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from solcx import compile_source, install_solc
from web3 import Web3

load_dotenv()

# Configuration

SOLIDITY_FILE = Path(__file__).parent / "PatientRecordContract.sol"
ABI_CACHE     = Path(__file__).parent / "contract_abi.json"
SOLC_VERSION  = "0.8.20"

SEPOLIA_RPC   = os.getenv("SEPOLIA_RPC_URL", "")
PRIVATE_KEY   = os.getenv("PRIVATE_KEY", "")
CONTRACT_ADDR = os.getenv("CONTRACT_ADDRESS", "")  


# ContractDeployer

class ContractDeployer:
    """
    Compiles the Solidity source and deploys it to an Ethereum network.

    Attributes
    
    w3          : active Web3 connection
    account     : deployer / signer account derived from PRIVATE_KEY
    abi         : contract ABI (list of dicts)
    bytecode    : compiled contract bytecode hex string
    """

    def __init__(self, rpc_url: str, private_key: str):
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not self.w3.is_connected():
            raise ConnectionError(f"Cannot connect to RPC: {rpc_url}")

        self.account  = self.w3.eth.account.from_key(private_key)
        self.abi      = None
        self.bytecode = None

        print(f"[ContractDeployer] Connected to {rpc_url}")
        print(f"[ContractDeployer] Deployer address: {self.account.address}")

    def compile(self, sol_file: Path) -> None:
        """Compile the Solidity source and cache the ABI to disk."""
        print(f"[ContractDeployer] Installing solc {SOLC_VERSION}…")
        install_solc(SOLC_VERSION)

        source = sol_file.read_text()
        compiled = compile_source(
            source,
            output_values=["abi", "bin"],
            solc_version=SOLC_VERSION,
        )
        contract_id = next(k for k in compiled if "PatientRecordContract" in k)
        interface   = compiled[contract_id]

        self.abi      = interface["abi"]
        self.bytecode = interface["bin"]

        ABI_CACHE.write_text(json.dumps(self.abi, indent=2))
        print(f"[ContractDeployer] Compiled OK. ABI cached → {ABI_CACHE}")

    def deploy(self) -> str:
        """Deploy the compiled contract and return the contract address."""
        if self.abi is None or self.bytecode is None:
            raise RuntimeError("Call compile() before deploy().")

        contract = self.w3.eth.contract(abi=self.abi, bytecode=self.bytecode)

        nonce    = self.w3.eth.get_transaction_count(self.account.address)
        gas_est  = contract.constructor().estimate_gas({"from": self.account.address})

        tx = contract.constructor().build_transaction({
            "from":     self.account.address,
            "nonce":    nonce,
            "gas":      gas_est + 10_000,          # small safety buffer
            "gasPrice": self.w3.eth.gas_price,
        })

        signed  = self.w3.eth.account.sign_transaction(tx, self.account.key)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)

        print(f"[ContractDeployer] Tx sent: {tx_hash.hex()}")
        print("[ContractDeployer] Waiting for confirmation…")

        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=300)
        address = receipt["contractAddress"]

        print(f"[ContractDeployer]  Deployed at: {address}")
        print(f"[ContractDeployer]   Gas used   : {receipt['gasUsed']}")
        print(f"[ContractDeployer]   Block       : {receipt['blockNumber']}")
        print(f"\n  Add to your .env:  CONTRACT_ADDRESS={address}\n")

        return address


# PatientRecordClient

class PatientRecordClient:
    """
    High-level  wrapper around the deployed PatientRecordContract.

    Methods mirror the Solidity contract's public interface plus convenience
    helpers for authorising providers and reading state.
    """

    def __init__(self, w3: Web3, contract_address: str, abi: list, private_key: str):
        self.w3       = w3
        self.account  = w3.eth.account.from_key(private_key)
        self.contract = w3.eth.contract(
            address=Web3.to_checksum_address(contract_address),
            abi=abi,
        )
        print(f"[PatientRecordClient] Connected to contract {contract_address}")

    # Internal helpers

    def _send_tx(self, fn_call, description: str) -> dict:
        """Sign, send, and wait for a transaction receipt."""
        nonce = self.w3.eth.get_transaction_count(self.account.address)
        tx    = fn_call.build_transaction({
            "from":     self.account.address,
            "nonce":    nonce,
            "gas":      300_000,
            "gasPrice": self.w3.eth.gas_price,
        })
        signed  = self.w3.eth.account.sign_transaction(tx, self.account.key)
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        print(f"  [{description}] Tx: {tx_hash.hex()}")
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)
        print(f"  [{description}] Confirmed in block {receipt['blockNumber']} "
              f"(gas used: {receipt['gasUsed']})")
        return receipt

    # Owner functions

    def authorise_provider(self, provider_address: str, status: bool = True) -> dict:
        """Grant or revoke provider authorisation."""
        fn = self.contract.functions.setProviderAuthorisation(
            Web3.to_checksum_address(provider_address), status
        )
        return self._send_tx(fn, "authorise_provider")

    # Core contract interactions

    def add_record(self, patient_name: str, diagnosis: str, treatment: str) -> dict:
        """Add a new patient record; returns the transaction receipt."""
        fn = self.contract.functions.addRecord(patient_name, diagnosis, treatment)
        receipt = self._send_tx(fn, "add_record")

        # Parse the RecordAdded event from the logs
        events = self.contract.events.RecordAdded().process_receipt(receipt)
        if events:
            record_id = events[0]["args"]["recordId"]
            print(f"  [add_record] New record ID: {record_id}")

        return receipt

    def transfer_record(self, record_id: int, new_provider: str) -> dict:
        """Transfer a record to another authorised provider."""
        fn = self.contract.functions.transferRecord(
            record_id,
            Web3.to_checksum_address(new_provider),
        )
        return self._send_tx(fn, "transfer_record")

    # Read / view functions (no gas)

    def get_record(self, record_id: int) -> dict:
        """Retrieve a patient record by ID."""
        result = self.contract.functions.getRecord(record_id).call()
        keys   = ["recordId", "patientName", "diagnosis",
                  "treatment", "providerAddress", "timestamp"]
        data   = dict(zip(keys, result))
        return data

    def get_total_records(self) -> int:
        return self.contract.functions.totalRecords().call()

    def is_authorised(self, address: str) -> bool:
        return self.contract.functions.isAuthorisedProvider(
            Web3.to_checksum_address(address)
        ).call()

    def print_record(self, record_id: int) -> None:
        rec = self.get_record(record_id)
        print(f"\n  ── Record #{rec['recordId']} ──────────────────────")
        print(f"     Patient   : {rec['patientName']}")
        print(f"     Diagnosis : {rec['diagnosis']}")
        print(f"     Treatment : {rec['treatment']}")
        print(f"     Provider  : {rec['providerAddress']}")
        print(f"     Timestamp : {rec['timestamp']}")


# Factory function – creates client from environment

def build_client(contract_address: str = "") -> PatientRecordClient:
    
    rpc_url  = os.getenv("SEPOLIA_RPC_URL", SEPOLIA_RPC)
    priv_key = os.getenv("PRIVATE_KEY",     PRIVATE_KEY)
    addr     = contract_address or os.getenv("CONTRACT_ADDRESS", CONTRACT_ADDR)

    w3 = Web3(Web3.HTTPProvider(rpc_url))
    if not w3.is_connected():
        raise ConnectionError(f"Cannot connect: {rpc_url}")

    abi = json.loads(ABI_CACHE.read_text()) if ABI_CACHE.exists() else []
    return PatientRecordClient(w3, addr, abi, priv_key)


# Main 

def main():
    rpc_url  = os.getenv("SEPOLIA_RPC_URL")
    priv_key = os.getenv("PRIVATE_KEY")

    if not rpc_url or not priv_key:
        print("[ERROR] Set SEPOLIA_RPC_URL and PRIVATE_KEY in your .env file.")
        return

    contract_address = os.getenv("CONTRACT_ADDRESS", "")

    # Deploy if no address is known
    if not contract_address:
        print("\n=== STEP 1: Compile & Deploy ===")
        deployer = ContractDeployer(rpc_url, priv_key)
        deployer.compile(SOLIDITY_FILE)
        contract_address = deployer.deploy()
        time.sleep(5)   # let Sepolia index the new contract
    else:
        print(f"\n=== STEP 1: Using existing contract {contract_address} ===")
        # Make sure ABI is compiled if cache is missing
        if not ABI_CACHE.exists():
            deployer = ContractDeployer(rpc_url, priv_key)
            deployer.compile(SOLIDITY_FILE)

    # Interact 
    print("\n=== STEP 2: Interact with PatientRecordContract ===")
    client = build_client(contract_address)

    print(f"\n[*] Total records before: {client.get_total_records()}")

    # Add two records
    print("\n[*] Adding patient record 1…")
    client.add_record("Saman Perera", "Fever", "Paracetamol 500mg")

    print("\n[*] Adding patient record 2…")
    client.add_record("Isuru Fernando", "Cough", "Amoxicillin 250mg")

    print(f"\n[*] Total records after : {client.get_total_records()}")

    # Read them back
    client.print_record(1)
    client.print_record(2)

    #Transfer a record to a second account 
    # The second account must already be authorised.
   
    second_provider = os.getenv("SECOND_PROVIDER_ADDRESS", "")
    if second_provider:
        print(f"\n=== STEP 3: Authorise second provider {second_provider} ===")
        client.authorise_provider(second_provider, True)

        print(f"\n[*] Transferring record 1 to {second_provider}…")
        client.transfer_record(1, second_provider)
        client.print_record(1)
    else:
        print("\n[!] Skipping transfer demo – set SECOND_PROVIDER_ADDRESS in .env")

    print("\n[✓] Done.\n")


if __name__ == "__main__":
    main()
