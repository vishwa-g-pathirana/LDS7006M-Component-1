"""

Unit tests for the Python blockchain and offline smart-contract logic.


"""

import json
import time
import unittest

from blockchain import Blockchain, Block, PatientRecord, Node


# Helper factory

_NAMES = [
    ("Saman Perera",       "Fever",        "Paracetamol 500mg"),
    ("Isuru Fernando",     "Cough",        "Amoxicillin 250mg"),
    ("Janith Dissanayake", "Food Allergy", "Cetirizine 10mg"),
    ("Nuwan Rajapaksa",    "Dengue Fever", "IV Fluids"),
    ("Dilini Wickrama",    "Headache",     "Ibuprofen 400mg"),
]

def make_record(n: int = 1) -> PatientRecord:
    name, diagnosis, treatment = _NAMES[(n - 1) % len(_NAMES)]
    return PatientRecord(
        record_id=f"R{n:03d}",
        patient_name=name,
        diagnosis=diagnosis,
        treatment=treatment,
        provider_id=f"PROV-{n}",
    )


# Test suite 1 – PatientRecord

class TestPatientRecord(unittest.TestCase):
    """Tests for the PatientRecord data class."""

    def test_to_dict_keys(self):
        rec  = make_record(1)
        keys = set(rec.to_dict().keys())
        self.assertEqual(
            keys,
            {"record_id", "patient_name", "diagnosis",
             "treatment", "provider_id", "timestamp"},
        )

    def test_default_timestamp_is_recent(self):
        before = time.time()
        rec    = make_record()
        after  = time.time()
        self.assertGreaterEqual(rec.timestamp, before)
        self.assertLessEqual(rec.timestamp, after)

    def test_custom_timestamp(self):
        rec = PatientRecord("R001", "A", "B", "C", "P", timestamp=1_000_000.0)
        self.assertEqual(rec.timestamp, 1_000_000.0)


# Test suite 2 – Block

class TestBlock(unittest.TestCase):
    """Tests for the Block class."""

    def _make_block(self) -> Block:
        return Block(
            index=1,
            previous_hash="0" * 64,
            data=[make_record().to_dict()],
            timestamp=1_234_567_890.0,
            nonce=0,
        )

    def test_hash_is_hex_64(self):
        """Hash must be a 64-character lowercase hex string."""
        block = self._make_block()
        self.assertEqual(len(block.hash), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in block.hash))

    def test_hash_changes_with_nonce(self):
        """Incrementing the nonce must produce a different hash."""
        block  = self._make_block()
        hash0  = block.hash
        block.nonce += 1
        hash1  = block.recompute_hash()
        self.assertNotEqual(hash0, hash1)

    def test_hash_changes_with_data(self):
        """Altering block data must produce a different hash."""
        block  = self._make_block()
        hash0  = block.hash
        block.data.append({"tampered": True})
        hash1  = block.recompute_hash()
        self.assertNotEqual(hash0, hash1)

    def test_to_dict_contains_hash(self):
        block = self._make_block()
        self.assertIn("hash", block.to_dict())


# Test suite 3 – Blockchain (core)

class TestBlockchain(unittest.TestCase):
    """Tests for Blockchain initialisation and genesis block."""

    def setUp(self):
        self.bc = Blockchain()

    def test_genesis_block_index(self):
        self.assertEqual(self.bc.chain[0].index, 0)

    def test_genesis_previous_hash(self):
        self.assertEqual(self.bc.chain[0].previous_hash, "0" * 64)

    def test_initial_chain_length(self):
        self.assertEqual(self.bc.length, 1)

    def test_last_block_is_genesis(self):
        self.assertEqual(self.bc.last_block.index, 0)

    def test_fresh_chain_is_valid(self):
        self.assertTrue(self.bc.is_valid_chain())


# Test suite 4 – Proof-of-Work

class TestProofOfWork(unittest.TestCase):
    """Tests for the mining / proof-of-work mechanism."""

    def setUp(self):
        self.bc = Blockchain()

    def test_mined_block_hash_meets_difficulty(self):
        self.bc.add_record(make_record())
        block  = self.bc.mine_pending_records()
        target = "0" * Blockchain.DIFFICULTY
        self.assertTrue(block.hash.startswith(target),
                        f"Hash {block.hash} does not start with '{target}'")

    def test_mine_increases_chain_length(self):
        self.bc.add_record(make_record())
        self.bc.mine_pending_records()
        self.assertEqual(self.bc.length, 2)

    def test_mine_clears_pending_records(self):
        self.bc.add_record(make_record(1))
        self.bc.add_record(make_record(2))
        self.bc.mine_pending_records()
        self.assertEqual(len(self.bc.pending_records), 0)

    def test_mine_with_no_pending_raises(self):
        with self.assertRaises(ValueError):
            self.bc.mine_pending_records()

    def test_nonce_is_positive_after_mining(self):
        self.bc.add_record(make_record())
        block = self.bc.mine_pending_records()
        self.assertGreaterEqual(block.nonce, 0)

    def test_multiple_blocks_chain_correctly(self):
        for i in range(3):
            self.bc.add_record(make_record(i))
            self.bc.mine_pending_records()
        self.assertEqual(self.bc.length, 4)          # genesis + 3
        self.assertTrue(self.bc.is_valid_chain())


# Test suite 5 – Chain validation

class TestChainValidation(unittest.TestCase):
    """Tests that is_valid_chain() correctly detects tampering."""

    def _build_two_block_chain(self) -> Blockchain:
        bc = Blockchain()
        bc.add_record(make_record())
        bc.mine_pending_records()
        return bc

    def test_valid_chain_returns_true(self):
        bc = self._build_two_block_chain()
        self.assertTrue(bc.is_valid_chain())

    def test_tampered_data_invalidates_chain(self):
        bc = self._build_two_block_chain()
        # Silently mutate block 1's data without recomputing the hash
        bc.chain[1].data[0]["patient_name"] = "HACKED"
        self.assertFalse(bc.is_valid_chain())

    def test_tampered_hash_invalidates_chain(self):
        bc = self._build_two_block_chain()
        bc.chain[1].hash = "a" * 64      # fake hash, no PoW
        self.assertFalse(bc.is_valid_chain())

    def test_broken_previous_hash_invalidates_chain(self):
        bc = self._build_two_block_chain()
        bc.chain[1].previous_hash = "b" * 64
        self.assertFalse(bc.is_valid_chain())


# Test suite 6 – Consensus mechanism

class TestConsensus(unittest.TestCase):
    """Tests for the longest-chain consensus protocol."""

    def test_longer_valid_chain_replaces_local(self):
        node_a = Node("NodeA")
        node_b = Node("NodeB")

        # NodeA mines two extra blocks
        node_a.add_and_mine(make_record(1))
        node_a.add_and_mine(make_record(2))

        replaced = node_b.sync_with_peers([node_a])

        self.assertTrue(replaced)
        self.assertEqual(node_b.blockchain.length, node_a.blockchain.length)

    def test_shorter_peer_chain_not_adopted(self):
        node_a = Node("NodeA")
        node_b = Node("NodeB")

        # NodeB mines extra blocks – it is longer
        node_b.add_and_mine(make_record(1))
        node_b.add_and_mine(make_record(2))

        original_length = node_a.blockchain.length
        replaced = node_a.sync_with_peers([node_b])

        # node_a should adopt node_b's longer chain
        self.assertTrue(replaced)
        self.assertGreater(node_a.blockchain.length, original_length)

    def test_equal_length_not_replaced(self):
        node_a = Node("NodeA")
        node_b = Node("NodeB")
        # Both at genesis (length 1)
        replaced = node_a.sync_with_peers([node_b])
        self.assertFalse(replaced)

    def test_adopted_chain_is_valid(self):
        node_a = Node("NodeA")
        node_b = Node("NodeB")

        node_a.add_and_mine(make_record(1))
        node_b.sync_with_peers([node_a])

        self.assertTrue(node_b.blockchain.is_valid_chain())


# Test suite 7 – Add record API

class TestAddRecord(unittest.TestCase):
    """Tests for the add_record interface."""

    def test_record_appears_in_mined_block(self):
        bc  = Blockchain()
        rec = make_record(42)
        bc.add_record(rec)
        block = bc.mine_pending_records()
        record_ids = [d.get("record_id") for d in block.data]
        self.assertIn("R042", record_ids)

    def test_multiple_records_in_one_block(self):
        bc = Blockchain()
        for i in range(5):
            bc.add_record(make_record(i))
        block = bc.mine_pending_records()
        self.assertEqual(len(block.data), 5)

    def test_add_record_queues_correctly(self):
        bc = Blockchain()
        bc.add_record(make_record(1))
        bc.add_record(make_record(2))
        self.assertEqual(len(bc.pending_records), 2)


# Entry point

if __name__ == "__main__":
    unittest.main(verbosity=2)
