from typing import List

from pydantic import Field

from core.models import LbeSerializer
from models.transactions.transaction import Transaction
from node.api.serializers.operation import (
    ChannelConfigOpSerializer,
    ChannelDepositOpSerializer,
    ChannelInscribeOpSerializer,
    ChannelWithdrawOpSerializer,
    ClaimPowRewardOpSerializer,
    LedgerOpSerializer,
    SDPActiveOpSerializer,
    SDPDeclareOpSerializer,
    SDPWithdrawOpSerializer,
    UnknownOpSerializer,
)
from node.api.serializers.proof import (
    ChannelInscribeProofSerializer,
    ChannelMultiSigProofSerializer,
    Ed25519SignatureSerializer,
    NoneProofSerializer,
    OperationProofSerializerField,
    UnknownProofSerializer,
    ZkAndEd25519ProofSerializer,
    ZkTransferProofSerializer,
)
from node.api.serializers.transaction import TransactionSerializer


def _proof_to_internal(proof) -> dict:
    if isinstance(proof, ZkTransferProofSerializer):
        return {"type": "ZkTransfer", "proof": proof.to_bytes()}
    if isinstance(proof, Ed25519SignatureSerializer):
        return {"type": "Ed25519", "signature": proof.root}
    if isinstance(proof, ZkAndEd25519ProofSerializer):
        return {
            "type": "ZkAndEd25519",
            "zk_proof": proof.zk_proof.to_bytes(),
            "ed25519_signature": proof.ed25519_signature,
        }
    if isinstance(proof, ChannelInscribeProofSerializer):
        return {
            "type": "ChannelInscribe",
            "signature": proof.signature,
            "step_proofs": [p.to_bytes() for p in proof.step_proofs],
        }
    if isinstance(proof, ChannelMultiSigProofSerializer):
        return {
            "type": "ChannelMultiSig",
            "signatures": [
                {"signature": s.signature, "channel_key_index": s.channel_key_index} for s in proof.signatures
            ],
        }
    if isinstance(proof, NoneProofSerializer):
        return {"type": "None"}
    if isinstance(proof, UnknownProofSerializer):
        return {"type": "Unknown", "raw": proof.raw}
    raise ValueError(f"Unsupported proof type: {type(proof).__name__}")


def _op_to_content(op) -> dict:
    if isinstance(op, UnknownOpSerializer):
        return {"type": "UnknownOp", "opcode": op.opcode, "raw_payload": op.payload}
    content_type = _CONTENT_TYPES.get(type(op))
    if content_type is None:
        raise ValueError(f"Unsupported mantle op type: {type(op).__name__}")
    return {"type": content_type, **op.model_dump()}


_CONTENT_TYPES = {
    LedgerOpSerializer: "LedgerTransfer",
    ChannelConfigOpSerializer: "ChannelConfig",
    ChannelInscribeOpSerializer: "ChannelInscribe",
    ChannelDepositOpSerializer: "ChannelDeposit",
    ChannelWithdrawOpSerializer: "ChannelWithdraw",
    SDPDeclareOpSerializer: "SDPDeclare",
    SDPWithdrawOpSerializer: "SDPWithdraw",
    SDPActiveOpSerializer: "SDPActive",
    ClaimPowRewardOpSerializer: "ClaimPowReward",
}


class SignedTransactionSerializer(LbeSerializer):
    transaction: TransactionSerializer = Field(alias="mantle_tx", description="Transaction.")
    operations_proofs: List[OperationProofSerializerField] = Field(
        alias="ops_proofs",
        description="List of OperationProof. Order should match `Self::transaction::ops`.",
    )

    def into_transaction(self) -> Transaction:
        ops = self.transaction.ops
        if len(ops) != len(self.operations_proofs):
            raise ValueError(
                f"Number of ops ({len(ops)}) does not match number of op proofs " f"({len(self.operations_proofs)})."
            )

        operations: List[dict] = [
            {"content": _op_to_content(op), "proof": _proof_to_internal(proof)}
            for op, proof in zip(ops, self.operations_proofs)
        ]

        return Transaction.model_validate(
            {
                "hash": self.transaction.hash,
                "operations": operations,
            }
        )
