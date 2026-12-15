"""Tests for node API serializers against the node 0.5.0 wire format.

block_0.5.0.json is a real devnet block (a PoW reward claim and a transfer);
the per-op tests patch its transaction with the payload under test.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from node.api.http import normalize_info_payload
from node.api.serializers.block import BlockSerializer
from node.api.serializers.fields import bytes_from_hex_or_intarray
from node.api.serializers.info import InfoSerializer
from node.api.serializers.operation import (
    ChannelConfigOpSerializer,
    ChannelInscribeOpSerializer,
    ClaimPowRewardOpSerializer,
    LedgerOpSerializer,
    SDPDeclareOpSerializer,
    UnknownOpSerializer,
)
from node.api.serializers.proof import NoneProofSerializer, ZkTransferProofSerializer

FIXTURES = Path(__file__).parent / "fixtures"
ZK_PROOF = {"pi_a": "01" * 32, "pi_b": "02" * 64, "pi_c": "03" * 32}


@pytest.fixture
def block() -> dict:
    return json.loads((FIXTURES / "block_0.5.0.json").read_text())


def with_op(block: dict, opcode: int, payload: dict, proof) -> dict:
    tx = block["transactions"][0]
    tx["mantle_tx"]["ops"] = [{"opcode": opcode, "payload": payload}]
    tx["ops_proofs"] = [proof]
    return block


def op_of(block: dict):
    return BlockSerializer.model_validate(block).transactions[0].transaction.ops[0]


def operation_of(block: dict):
    return BlockSerializer.model_validate(block).transactions[0].into_transaction().operations[0]


class TestInfoNormalization:
    def test_nested_format(self):
        payload = {
            "cryptarchia_info": {"lib": "aa", "lib_slot": 9, "tip": "bb", "slot": 10, "height": 3},
            "mode": {"Started": "Online"},
        }
        info = InfoSerializer.model_validate(normalize_info_payload(payload))
        assert info.mode == "Online"
        assert info.height == 3
        assert info.tip == "bb"

    def test_flat_format_passes_through(self):
        payload = {"lib": "aa", "tip": "bb", "slot": 1, "height": 2, "mode": "Online"}
        info = InfoSerializer.model_validate(normalize_info_payload(payload))
        assert info.mode == "Online"
        assert info.height == 2

    def test_021_format_with_state_and_phase(self):
        # 0.2.x nodes report "state" instead of "mode" and add a top-level "phase".
        payload = {
            "cryptarchia_info": {"lib": "aa", "lib_slot": 9, "tip": "bb", "slot": 10, "height": 3, "state": "Online"},
            "phase": "Following",
        }
        info = InfoSerializer.model_validate(normalize_info_payload(payload))
        assert info.mode == "Online"
        assert info.height == 3


class TestBaseUrl:
    @staticmethod
    def _base_url(host, port=8080, protocol="http") -> str:
        from types import SimpleNamespace

        from node.api.http import HttpNodeApi

        settings = SimpleNamespace(
            node_api_host=host, node_api_port=port, node_api_protocol=protocol, node_api_timeout=60, node_api_auth=None
        )
        return HttpNodeApi(settings).base_url

    def test_full_url_host_wins_over_protocol_and_port(self):
        url = self._base_url("https://devnet.blockchain.logos.co/node/1", port=8080, protocol="http")
        assert url == "https://devnet.blockchain.logos.co/node/1/"

    def test_host_with_path(self):
        assert self._base_url("example.com/node/1", port=0, protocol="https") == "https://example.com/node/1/"

    def test_plain_host_and_port(self):
        assert self._base_url("127.0.0.1", port=18080) == "http://127.0.0.1:18080"


class TestHexOrIntArrayField:
    def test_accepts_hex_string(self):
        assert bytes_from_hex_or_intarray("68656c6c6f") == b"hello"

    def test_accepts_int_array(self):
        assert bytes_from_hex_or_intarray([104, 101, 108, 108, 111]) == b"hello"

    def test_rejects_other_types(self):
        with pytest.raises(ValueError):
            bytes_from_hex_or_intarray(42)


class TestBlockParsing:
    def test_parses_real_block(self, block):
        parsed = BlockSerializer.model_validate(block)
        assert parsed.header.slot == block["header"]["slot"]
        assert len(parsed.transactions) == len(block["transactions"])

    def test_tx_hash_comes_from_node(self, block):
        parsed = BlockSerializer.model_validate(block)
        tx = parsed.transactions[0].into_transaction()
        expected = bytes.fromhex(block["transactions"][0]["mantle_tx"]["hash"])
        assert tx.hash == expected

    def test_leader_proof(self, block):
        parsed = BlockSerializer.model_validate(block).into_block()
        proof = block["header"]["proof_of_leadership"]
        assert parsed.proof_of_leadership.reward_commitment == bytes.fromhex(proof["reward_commitment"])
        assert parsed.proof_of_leadership.reward_value == proof["reward_value"]

    def test_real_ops(self, block):
        parsed = BlockSerializer.model_validate(block)
        claim, transfer = parsed.transactions[0].transaction.ops
        assert isinstance(claim, ClaimPowRewardOpSerializer)
        assert isinstance(transfer, LedgerOpSerializer)
        claim_proof, transfer_proof = parsed.transactions[0].operations_proofs
        assert isinstance(claim_proof, NoneProofSerializer)
        assert isinstance(transfer_proof, ZkTransferProofSerializer)

    def test_into_block_roundtrip(self, block):
        parsed = BlockSerializer.model_validate(block).into_block()
        assert parsed.hash == bytes.fromhex(block["header"]["id"])
        claim, transfer = parsed.transactions[0].operations
        assert claim.content.type == "ClaimPowReward"
        assert claim.proof.type == "None"
        assert transfer.content.type == "LedgerTransfer"
        assert transfer.proof.type == "ZkTransfer"
        assert len(transfer.proof.proof) == 128
        payload = block["transactions"][0]["mantle_tx"]["ops"][1]["payload"]
        assert transfer.content.outputs == [bytes.fromhex(c) for c in payload["outputs"]]
        assert transfer.content.excess_value == payload["excess_value"]

    def test_missing_header_id_is_rejected(self, block):
        del block["header"]["id"]
        with pytest.raises(ValidationError):
            BlockSerializer.model_validate(block)

    def test_missing_hash_is_rejected(self, block):
        # The hash is computed by the node; a payload without it must not be ingested.
        del block["transactions"][0]["mantle_tx"]["hash"]
        with pytest.raises(ValidationError):
            BlockSerializer.model_validate(block)


class TestUnknownOps:
    def test_unknown_opcode_is_preserved_not_fatal(self, block):
        block["transactions"][0]["mantle_tx"]["ops"][0]["opcode"] = 99
        parsed = BlockSerializer.model_validate(block)
        op = parsed.transactions[0].transaction.ops[0]
        assert isinstance(op, UnknownOpSerializer)
        assert op.opcode == 99
        content = parsed.transactions[0].into_transaction().operations[0].content
        assert content.type == "UnknownOp"
        assert content.opcode == 99
        assert content.raw_payload is not None  # raw payload preserved verbatim

    def test_malformed_op_is_preserved_not_fatal(self, block):
        operation = operation_of(with_op(block, 48, {"rewards_root": "aa" * 32}, {"None": None}))
        assert operation.content.type == "UnknownOp"
        assert operation.content.opcode == 48
        assert operation.proof.type == "None"

    def test_unknown_tagged_proof_is_preserved_not_fatal(self, block):
        block["transactions"][0]["ops_proofs"][0] = {"FutureProof": {"bytes": "aa"}}
        operation = operation_of(block)
        assert operation.proof.type == "Unknown"
        assert operation.proof.raw == {"FutureProof": {"bytes": "aa"}}


class TestChannelOps:
    def test_channel_config(self, block):
        payload = {
            "channel": "ab" * 32,
            "parent": "00" * 32,
            "keys": ["cd" * 32],
            "posting_timeframe": 10,
            "posting_timeout": 20,
            "configuration_threshold": 1,
        }
        proof = {"ChannelMultiSigProof": {"signatures": [{"signature": "ee" * 64, "channel_key_index": 0}]}}
        block = with_op(block, 16, payload, proof)
        assert isinstance(op_of(block), ChannelConfigOpSerializer)
        operation = operation_of(block)
        assert operation.content.type == "ChannelConfig"
        assert operation.content.parent == b"\x00" * 32
        assert operation.proof.type == "ChannelMultiSig"
        assert operation.proof.signatures[0].channel_key_index == 0

    def test_channel_inscribe_with_mini_blocks(self, block):
        step = {
            "inputs": ["aa" * 32],
            "outputs": ["bb" * 32],
            "commitment_merkle_root": "cc" * 32,
            "inscription": "68690a",
        }
        payload = {
            "channel_id": "01" * 32,
            "inscription": "68656c6c6f",
            "parent": "02" * 32,
            "signer": "03" * 32,
            "mini_blocks": [[step, step]],
        }
        proof = {"ChannelInscribe": {"signature": "04" * 64, "step_proofs": [ZK_PROOF, ZK_PROOF]}}
        block = with_op(block, 17, payload, proof)
        assert isinstance(op_of(block), ChannelInscribeOpSerializer)
        operation = operation_of(block)
        assert operation.content.inscription == b"hello"
        assert operation.content.mini_blocks[0][1].outputs == [bytes.fromhex("bb" * 32)]
        assert operation.proof.type == "ChannelInscribe"
        assert len(operation.proof.step_proofs) == 2
        dumped = operation.model_dump(mode="json")
        assert dumped["content"]["mini_blocks"][0][0]["inscription"] == "68690a"

    @pytest.mark.parametrize(
        ("opcode", "payload", "expected_type"),
        [
            (
                18,
                {
                    "channel_id": "aa" * 32,
                    "inputs": ["bb" * 32],
                    "outputs": ["cc" * 32],
                    "commitment_merkle_root": "dd" * 32,
                    "excess_value": 3,
                    "metadata": [190, 239],
                },
                "ChannelDeposit",
            ),
            (
                19,
                {"channel_id": "aa" * 32, "inputs": ["bb" * 32], "outputs": [], "commitment_merkle_root": "dd" * 32},
                "ChannelWithdraw",
            ),
        ],
        ids=["deposit", "withdraw"],
    )
    def test_channel_note_ops(self, block, opcode, payload, expected_type):
        content = operation_of(with_op(block, opcode, payload, {"ZkTransfer": ZK_PROOF})).content
        assert content.type == expected_type
        assert content.inputs == [bytes.fromhex("bb" * 32)]


class TestSdpOps:
    def test_sdp_declare(self, block):
        payload = {
            "service_type": "BN",
            "locators": ["/ip4/127.0.0.1/udp/3000/quic-v1"],
            "provider_id": "aa" * 32,
            "zk_id": "bb" * 32,
            "note_pk": "cc" * 32,
            "note_stake_pk": "dd" * 32,
            "inputs": ["ee" * 32],
            "commitment_merkle_root": "ff" * 32,
            "amount": 1000,
        }
        proof = {"ZkAndEd25519Sigs": {"zk_proof": ZK_PROOF, "ed25519_sig": "04" * 64}}
        block = with_op(block, 32, payload, proof)
        assert isinstance(op_of(block), SDPDeclareOpSerializer)
        operation = operation_of(block)
        assert operation.content.type == "SDPDeclare"
        assert operation.content.note_pk == bytes.fromhex("cc" * 32)
        assert operation.content.amount == 1000
        assert operation.proof.type == "ZkAndEd25519"
        assert len(operation.proof.zk_proof) == 128

    def test_sdp_withdraw(self, block):
        payload = {
            "declaration_id": "aa" * 32,
            "service_note_nullifier": "bb" * 32,
            "outputs": ["cc" * 32],
            "excess_value": 5,
        }
        content = operation_of(with_op(block, 33, payload, {"ZkTransfer": ZK_PROOF})).content
        assert content.type == "SDPWithdraw"
        assert content.service_note_nullifier == bytes.fromhex("bb" * 32)
        assert content.model_dump(mode="json")["outputs"] == ["cc" * 32]


class TestUncles:
    def test_uncle_headers_are_kept(self, block):
        uncle_header = dict(block["header"], id="ab" * 32, slot=block["header"]["slot"] - 1)
        block["uncle_headers"] = [{"header": uncle_header, "signature": "cd" * 64}]
        parsed = BlockSerializer.model_validate(block).into_block()
        assert len(parsed.uncles) == 1
        uncle = parsed.uncles[0]
        assert uncle.hash == bytes.fromhex("ab" * 32)
        assert uncle.slot == block["header"]["slot"] - 1
        assert uncle.parent_block == bytes.fromhex(block["header"]["parent_block"])
        assert uncle.reward_commitment == bytes.fromhex(block["header"]["proof_of_leadership"]["reward_commitment"])
        # Round-trips through the JSON column shape.
        assert parsed.model_dump(mode="json")["uncles"][0]["hash"] == "ab" * 32

    def test_block_without_uncles_has_none(self, block):
        block["uncle_headers"] = []
        assert BlockSerializer.model_validate(block).into_block().uncles == []
