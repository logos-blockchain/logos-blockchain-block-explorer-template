from abc import ABC, abstractmethod
from typing import Annotated, Any, Optional, Union

from pydantic import BeforeValidator, Field, RootModel

from core.models import LbeSerializer
from models.transactions.operations.proofs import (
    ChannelInscribeProof,
    ChannelMultiSignature,
    Ed25519Signature,
    LbeSignature,
    NoneProof,
    UnknownSignature,
    ZkAndEd25519Proof,
    ZkTransferProof,
)
from node.api.serializers.fields import BytesFromHex, BytesFromHexOrIntArray


class OperationProofSerializer(ABC):
    @abstractmethod
    def into_operation_proof(cls) -> LbeSignature:
        raise NotImplementedError


class Ed25519SignatureSerializer(OperationProofSerializer, RootModel[bytes]):
    root: BytesFromHexOrIntArray

    def into_operation_proof(self) -> LbeSignature:
        return Ed25519Signature.model_validate(
            {
                "signature": self.root,
            }
        )


class ZkTransferProofSerializer(OperationProofSerializer, LbeSerializer):
    """Groth16 ZK transfer proof: pi_a (32B) + pi_b (64B) + pi_c (32B) = 128 bytes total."""

    pi_a: BytesFromHexOrIntArray
    pi_b: BytesFromHexOrIntArray
    pi_c: BytesFromHexOrIntArray

    def to_bytes(self) -> bytes:
        return self.pi_a + self.pi_b + self.pi_c

    def into_operation_proof(self) -> LbeSignature:
        return ZkTransferProof.model_validate({"proof": self.to_bytes()})


class ZkAndEd25519ProofSerializer(OperationProofSerializer, LbeSerializer):
    zk_proof: ZkTransferProofSerializer
    ed25519_signature: BytesFromHexOrIntArray = Field(alias="ed25519_sig")

    def into_operation_proof(self) -> LbeSignature:
        return ZkAndEd25519Proof.model_validate(
            {"zk_proof": self.zk_proof.to_bytes(), "ed25519_signature": self.ed25519_signature}
        )


class ChannelInscribeProofSerializer(OperationProofSerializer, LbeSerializer):
    """The signer's signature plus one ZK transfer proof per mini-block step."""

    signature: BytesFromHexOrIntArray
    step_proofs: list[ZkTransferProofSerializer]

    def into_operation_proof(self) -> LbeSignature:
        return ChannelInscribeProof.model_validate(
            {"signature": self.signature, "step_proofs": [p.to_bytes() for p in self.step_proofs]}
        )


class IndexedSignatureSerializer(LbeSerializer):
    signature: BytesFromHexOrIntArray = Field(description="Ed25519 signature bytes.")
    channel_key_index: int = Field(description="Index into the channel's key list (u16).")


class ChannelMultiSigProofSerializer(OperationProofSerializer, LbeSerializer):
    """Multi-signature proof for channel config ops."""

    signatures: list[IndexedSignatureSerializer]

    def into_operation_proof(self) -> LbeSignature:
        return ChannelMultiSignature.model_validate(
            {
                "signatures": [
                    {"signature": s.signature, "channel_key_index": s.channel_key_index} for s in self.signatures
                ],
            }
        )


class NoneProofSerializer(OperationProofSerializer, LbeSerializer):
    """Ops that carry no proof (ClaimPowReward).

    Serialized by the node as `{"None": null}`; older builds used the bare
    string "NoProof".
    """

    def into_operation_proof(self) -> LbeSignature:
        return NoneProof()


class UnknownProofSerializer(OperationProofSerializer, LbeSerializer):
    """Fallback for proof variants without a typed serializer (e.g. NoProof).

    Preserves the raw value verbatim so unknown proof types never break block
    ingestion.
    """

    raw: Optional[Any] = None

    def into_operation_proof(self) -> LbeSignature:
        return UnknownSignature.model_validate({"raw": self.raw})


PROOF_TAG_TO_SERIALIZER = {
    "Ed25519Sig": Ed25519SignatureSerializer,
    "ZkTransfer": ZkTransferProofSerializer,
    "ZkAndEd25519Sigs": ZkAndEd25519ProofSerializer,
    "ChannelInscribe": ChannelInscribeProofSerializer,
    "ChannelMultiSigProof": ChannelMultiSigProofSerializer,
}
NO_PROOF_MARKERS = ("None", "NoProof")


def _parse_proof(data: Any) -> OperationProofSerializer:
    if isinstance(data, OperationProofSerializer):
        return data
    if data is None or data in NO_PROOF_MARKERS:
        return NoneProofSerializer()
    if isinstance(data, dict):
        if len(data) == 1 and next(iter(data)) in NO_PROOF_MARKERS:
            return NoneProofSerializer()
        for tag, serializer_class in PROOF_TAG_TO_SERIALIZER.items():
            if tag in data:
                try:
                    return serializer_class.model_validate(data[tag])
                except Exception:
                    break
    # Unit variants (e.g. "NoProof") arrive as plain strings; unknown tagged
    # variants arrive as dicts that matched no known tag. Keep them verbatim.
    return UnknownProofSerializer.model_validate({"raw": data})


OperationProofSerializerVariants = Union[
    Ed25519SignatureSerializer,
    ZkTransferProofSerializer,
    ZkAndEd25519ProofSerializer,
    ChannelInscribeProofSerializer,
    ChannelMultiSigProofSerializer,
    NoneProofSerializer,
    UnknownProofSerializer,
]
OperationProofSerializerField = Annotated[
    OperationProofSerializerVariants,
    BeforeValidator(_parse_proof),
]
