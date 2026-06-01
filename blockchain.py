"""

Blockchain for Hospital Patient Record Management

Design:
  Block              – a single block in the chain
  Blockchain         – the chain with PoW and consensus
  PatientRecord      – data payload stored in each block
  Node               – simulates a network peer (for consensus demo)
"""

import hashlib
import json
import time
from typing import List, Optional


# PatientRecord – the data payload

class PatientRecord:
    """Represents an immutable patient record stored inside a block."""

    def __init__(
        self,
        record_id: str,
        patient_name: str,
        diagnosis: str,
        treatment: str,
        provider_id: str,
        timestamp: Optional[float] = None,
    ):
        self.record_id = record_id
        self.patient_name = patient_name
        self.diagnosis = diagnosis
        self.treatment = treatment
        self.provider_id = provider_id
        self.timestamp = timestamp or time.time()

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "patient_name": self.patient_name,
            "diagnosis": self.diagnosis,
            "treatment": self.treatment,
            "provider_id": self.provider_id,
            "timestamp": self.timestamp,
        }

    def __repr__(self) -> str:
        return (
            f"PatientRecord(id={self.record_id}, "
            f"patient={self.patient_name}, provider={self.provider_id})"
        )


# Block

class Block:
    """
    A single block in the blockchain.

    Attributes
    index          : position of the block in the chain (genesis = 0)
    previous_hash  : SHA-256 hash of the preceding block
    timestamp      : Unix epoch when the block was created
    data           : list of PatientRecord dicts stored in this block
    nonce          : integer incremented during proof-of-work mining
    hash           : SHA-256 fingerprint of this block's contents
    """

    def __init__(
        self,
        index: int,
        previous_hash: str,
        data: List[dict],
        timestamp: Optional[float] = None,
        nonce: int = 0,
    ):
        self.index = index
        self.previous_hash = previous_hash
        self.timestamp = timestamp or time.time()
        self.data = data          # list of PatientRecord dicts
        self.nonce = nonce
        self.hash = self._compute_hash()

    # Hashing

    def _compute_hash(self) -> str:
        """Return the SHA-256 hex digest of the block's canonical JSON."""
        block_string = json.dumps(self._block_dict(), sort_keys=True)
        return hashlib.sha256(block_string.encode()).hexdigest()

    def _block_dict(self) -> dict:
        return {
            "index": self.index,
            "previous_hash": self.previous_hash,
            "timestamp": self.timestamp,
            "data": self.data,
            "nonce": self.nonce,
        }

    def recompute_hash(self) -> str:
        self.hash = self._compute_hash()
        return self.hash

    # Display

    def to_dict(self) -> dict:
        d = self._block_dict()
        d["hash"] = self.hash
        return d

    def __repr__(self) -> str:
        return (
            f"Block(index={self.index}, "
            f"nonce={self.nonce}, "
            f"hash={self.hash[:12]}...)"
        )


# Blockchain

class Blockchain:
    """
    Full blockchain with proof-of-work and a simple longest-chain consensus.

    Proof-of-Work
    The hash of a valid block must start with `difficulty` leading zeros.
    The nonce is incremented until this condition is satisfied.

    Consensus
    When multiple nodes exist, the longest valid chain wins.  
    call `resolve_conflicts(peer_chains)` to adopt a longer
    chain received from peers.
    """

    DIFFICULTY = 3          # number of leading zeros required
    MINING_REWARD_ID = "MINING_REWARD"

    def __init__(self):
        self.chain: List[Block] = []
        self.pending_records: List[dict] = []
        self._create_genesis_block()

    # Genesis

    def _create_genesis_block(self) -> None:
        """Create the first (genesis) block with hard-coded values."""
        genesis = Block(
            index=0,
            previous_hash="0" * 64,
            data=[{"message": "Genesis Block – HealthCare Innovations Ltd."}],
            timestamp=0.0,   # fixed timestamp makes genesis deterministic
            nonce=0,
        )
        genesis.hash = genesis._compute_hash()
        self.chain.append(genesis)

    # Properties

    @property
    def last_block(self) -> Block:
        return self.chain[-1]

    @property
    def length(self) -> int:
        return len(self.chain)

    # Adding records

    def add_record(self, record: PatientRecord) -> None:
        """Queue a patient record for inclusion in the next mined block."""
        self.pending_records.append(record.to_dict())

    # Proof-of-Work mining

    def _proof_of_work(self, block: Block) -> str:
        """
        Increment the block nonce until the hash satisfies the difficulty
        target (i.e. starts with DIFFICULTY leading zeros).

        Returns the valid hash.
        """
        target = "0" * self.DIFFICULTY
        block.nonce = 0
        computed = block.recompute_hash()

        while not computed.startswith(target):
            block.nonce += 1
            computed = block.recompute_hash()

        return computed

    def mine_pending_records(self, miner_address: str = "miner_node") -> Block:
        """
        Bundle all pending records into a new block, mine it, and add it
        to the chain.

        Parameters
        miner_address : identifier of the node doing the mining work
        """
        if not self.pending_records:
            raise ValueError("No pending records to mine.")

        new_block = Block(
            index=self.last_block.index + 1,
            previous_hash=self.last_block.hash,
            data=list(self.pending_records),   # copy
        )

        print(f"  Mining block {new_block.index} "
              f"(difficulty={self.DIFFICULTY})…", end=" ", flush=True)
        start = time.time()
        new_block.hash = self._proof_of_work(new_block)
        elapsed = time.time() - start
        print(f"done in {elapsed:.3f}s  nonce={new_block.nonce}")

        self.chain.append(new_block)
        self.pending_records.clear()
        return new_block

    # Validation

    def is_valid_chain(self, chain: Optional[List[Block]] = None) -> bool:
        """
        Validate every block in *chain* (defaults to self.chain):
          1. Each block's stored hash matches a fresh computation.
          2. Each block's previous_hash matches the preceding block's hash.
          3. Each block's hash satisfies the proof-of-work difficulty.
        """
        chain = chain or self.chain
        target = "0" * self.DIFFICULTY

        for i in range(1, len(chain)):
            current = chain[i]
            previous = chain[i - 1]

            # Re-compute and compare
            if current.hash != current._compute_hash():
                print(f"  [INVALID] Block {i}: hash mismatch.")
                return False

            # Chain linkage
            if current.previous_hash != previous.hash:
                print(f"  [INVALID] Block {i}: broken chain link.")
                return False

            # PoW target (genesis block is exempt)
            if not current.hash.startswith(target):
                print(f"  [INVALID] Block {i}: PoW target not met.")
                return False

        return True

    # Consensus – longest valid chain wins

    def resolve_conflicts(self, peer_chains: List[List[Block]]) -> bool:
        """
        Compare this node's chain against chains received from peers.
        Replace the local chain with the longest valid chain found.

        Returns True if the chain was replaced, False otherwise.
        """
        best_chain = self.chain
        best_length = self.length
        replaced = False

        for peer_chain in peer_chains:
            if len(peer_chain) > best_length and self.is_valid_chain(peer_chain):
                best_length = len(peer_chain)
                best_chain = peer_chain
                replaced = True

        if replaced:
            self.chain = best_chain
            print(f"  Consensus: chain replaced – new length {self.length}.")
        else:
            print(f"  Consensus: local chain authoritative (length {self.length}).")

        return replaced

    # Display helpers

    def print_chain(self) -> None:
        print("\n" + "=" * 60)
        print(f"  BLOCKCHAIN  ({self.length} blocks, difficulty={self.DIFFICULTY})")
        print("=" * 60)
        for block in self.chain:
            print(f"\n  Block #{block.index}")
            print(f"    Timestamp   : {block.timestamp}")
            print(f"    Prev Hash   : {block.previous_hash[:20]}…")
            print(f"    Hash        : {block.hash[:20]}…")
            print(f"    Nonce       : {block.nonce}")
            print(f"    Records     : {len(block.data)}")
        print("=" * 60 + "\n")


# Node – simulates a network peer for consensus demonstration

class Node:
    """
    Represents a network participant that maintains its own copy of the
    blockchain.  Used to demonstrate consensus between peers.
    """

    def __init__(self, node_id: str):
        self.node_id = node_id
        self.blockchain = Blockchain()

    def add_and_mine(self, record: PatientRecord) -> Block:
        self.blockchain.add_record(record)
        return self.blockchain.mine_pending_records(miner_address=self.node_id)

    def sync_with_peers(self, peers: List["Node"]) -> bool:
        peer_chains = [peer.blockchain.chain for peer in peers]
        return self.blockchain.resolve_conflicts(peer_chains)

    def __repr__(self) -> str:
        return f"Node({self.node_id}, chain_length={self.blockchain.length})"


# Demo / manual test

def run_demo():
    print("\n" + "=" * 60)
    print("  PRChain Solutions – Hospital Blockchain Demo")
    print("=" * 60)

    # ---- Create blockchain ------------------------------------------------
    bc = Blockchain()
    print(f"\n[+] Genesis block created: {bc.last_block}")

    # ---- Add patient records and mine ------------------------------------
    records = [
        PatientRecord("R001", "Saman Perera",   "Fever",         "Paracetamol 500mg",     "PROV-A"),
        PatientRecord("R002", "Isuru Fernando", "Cough",         "Amoxicillin 250mg",      "PROV-A"),
    ]
    for r in records:
        bc.add_record(r)
        print(f"[+] Queued record: {r}")

    mined = bc.mine_pending_records(miner_address="hospital_node_1")
    print(f"[+] Mined: {mined}")

    # ---- Transfer record (add to next block) ----------------------------
    transfer_record = PatientRecord(
        "R003", "Janith Dissanayake", "Food Allergy",
        "Cetirizine 10mg", "PROV-B"
    )
    bc.add_record(transfer_record)
    bc.mine_pending_records(miner_address="hospital_node_2")

    # ---- Validate --------------------------------------------------------
    print("\n[*] Validating chain…")
    valid = bc.is_valid_chain()
    print(f"    Chain valid: {valid}")

    # ---- Print chain -----------------------------------------------------
    bc.print_chain()

    # ---- Consensus demo --------------------------------------------------
    print("[*] Consensus demonstration – two nodes, one longer chain")
    node_a = Node("NodeA")
    node_b = Node("NodeB")

    # NodeA mines two extra blocks
    node_a.add_and_mine(PatientRecord("R010", "Nuwan Rajapaksa",  "Dengue Fever",  "IV Fluids",        "PROV-C"))
    node_a.add_and_mine(PatientRecord("R011", "Dilini Wickrama",  "Food Allergy",  "Antihistamine",    "PROV-C"))

    print(f"\n  Before sync: {node_a}  |  {node_b}")
    replaced = node_b.sync_with_peers([node_a])
    print(f"  After  sync: {node_a}  |  {node_b}")
    print(f"  Chain replaced on NodeB: {replaced}")

    print("\n[✓] Demo complete.\n")


if __name__ == "__main__":
    run_demo()
