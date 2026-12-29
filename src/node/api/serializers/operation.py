import logging
from typing import Annotated, Any, List, Optional, Self, Union

from pydantic import AliasChoices, BeforeValidator, Field

from core.models import LbeSerializer
from models.transactions.operations.contents import SDPDeclareServiceType
from node.api.serializers.fields import BytesFromHex, BytesFromHexOrIntArray

logger = logging.getLogger(__name__)

# Mantle op opcodes (node 0.5.0: core/src/mantle/ops/op.rs).
OPCODE_TRANSFER = 0  # 0x00
OPCODE_CHANNEL_CONFIG = 16  # 0x10
OPCODE_CHANNEL_INSCRIBE = 17  # 0x11
OPCODE_CHANNEL_DEPOSIT = 18  # 0x12
OPCODE_CHANNEL_WITHDRAW = 19  # 0x13
OPCODE_SDP_DECLARE = 32  # 0x20
OPCODE_SDP_WITHDRAW = 33  # 0x21
OPCODE_SDP_ACTIVE = 34  # 0x22
OPCODE_CLAIM_POW_REWARD = 48  # 0x30


class LedgerOpSerializer(LbeSerializer):
    """Transfer op (opcode 0): spends notes by nullifier and creates note commitments."""

    inputs: List[BytesFromHex] = Field(description="Input note nullifiers (Fr).")
    outputs: List[BytesFromHex] = Field(description="Output note commitments (Fr).")
    commitment_merkle_root: BytesFromHex = Field(description="Note commitment tree root the inputs are proven against.")
    excess_value: int = Field(description="Inputs minus outputs, paid as fee.")


class ChannelConfigOpSerializer(LbeSerializer):
    """Channel config op (opcode 16): configures a channel's keys, timeframes and threshold."""

    channel: BytesFromHexOrIntArray = Field(description="Channel ID.")
    parent: BytesFromHexOrIntArray = Field(description="Parent config message id.")
    keys: List[BytesFromHexOrIntArray] = Field(description="Channel signing public keys.")
    posting_timeframe: int = Field(description="Posting timeframe in slots (u32).")
    posting_timeout: int = Field(description="Posting timeout in slots (u32).")
    configuration_threshold: int = Field(description="Signatures required to reconfigure (u16).")


class ChannelStepSerializer(LbeSerializer):
    """One step of a channel mini-block: a note transfer with its inscription."""

    inputs: List[BytesFromHex] = Field(description="Input note nullifiers (Fr).")
    outputs: List[BytesFromHex] = Field(description="Output note commitments (Fr).")
    commitment_merkle_root: BytesFromHex = Field(description="Note commitment tree root.")
    inscription: BytesFromHexOrIntArray = Field(description="Step inscription bytes.")


class ChannelDepositOpSerializer(LbeSerializer):
    """Channel deposit op (opcode 18): moves notes into a channel."""

    channel_id: BytesFromHexOrIntArray = Field(description="Channel ID.")
    inputs: List[BytesFromHex] = Field(description="Input note nullifiers (Fr).")
    outputs: List[BytesFromHex] = Field(description="Output note commitments (Fr).")
    commitment_merkle_root: BytesFromHex = Field(description="Note commitment tree root.")
    excess_value: int = Field(description="Inputs minus outputs.")
    metadata: BytesFromHexOrIntArray = Field(description="Deposit metadata bytes.")


class ChannelWithdrawOpSerializer(LbeSerializer):
    """Channel withdraw op (opcode 19): moves notes out of a channel."""

    channel_id: BytesFromHexOrIntArray = Field(description="Channel ID.")
    inputs: List[BytesFromHex] = Field(description="Input note nullifiers (Fr).")
    outputs: List[BytesFromHex] = Field(description="Output note commitments (Fr).")
    commitment_merkle_root: BytesFromHex = Field(description="Note commitment tree root.")


class ChannelInscribeOpSerializer(LbeSerializer):
    """Channel inscribe op (opcode 17): writes an inscription and its mini-blocks to a channel."""

    channel_id: BytesFromHexOrIntArray = Field(description="Channel ID.")
    inscription: BytesFromHexOrIntArray = Field(description="Inscription bytes.")
    parent: BytesFromHexOrIntArray = Field(description="Parent inscription message id.")
    signer: BytesFromHex = Field(description="Signer public key in hex format.")
    mini_blocks: List[List[ChannelStepSerializer]] = Field(default_factory=list, description="Mini-blocks of steps.")


class SDPDeclareOpSerializer(LbeSerializer):
    """SDP declare op (opcode 32): registers a service provider and locks its stake."""

    service_type: SDPDeclareServiceType
    locators: List[str] = Field(description="Multiaddr strings, e.g. /ip4/.../udp/.../quic-v1.")
    provider_id: BytesFromHex = Field(description="Provider ID in hex format.")
    zk_id: BytesFromHex = Field(description="ZK ID in hex format.")
    note_pk: BytesFromHex = Field(description="Key the service note and rewards are created under.")
    note_stake_pk: BytesFromHex = Field(description="Staking key of the service note.")
    inputs: List[BytesFromHex] = Field(description="Input note nullifiers (Fr).")
    commitment_merkle_root: BytesFromHex = Field(description="Note commitment tree root.")
    amount: int = Field(description="Stake locked in the service note.")


class SDPActiveOpSerializer(LbeSerializer):
    """SDP active op (opcode 34): proves a declared provider is online."""

    declaration_id: BytesFromHex = Field(description="Declaration ID in hex format.")
    nonce: int = Field(description="Activity nonce in u64 format.")
    metadata: Optional[Any] = Field(
        default=None,
        description="Service-specific metadata (e.g. Blend session/proofs). Stored verbatim.",
    )


class SDPWithdrawOpSerializer(LbeSerializer):
    """SDP withdraw op (opcode 33): releases a provider's service note."""

    declaration_id: BytesFromHex = Field(description="Declaration ID in hex format.")
    service_note_nullifier: BytesFromHex = Field(description="Nullifier of the service note.")
    outputs: List[BytesFromHex] = Field(description="Output note commitments (Fr).")
    excess_value: int = Field(description="Service note value minus outputs.")


class ClaimPowRewardOpSerializer(LbeSerializer):
    """Claim PoW reward op (opcode 48): redeems a mined puzzle ticket.

    Carries no proof (OpProof::None). `block_hash` is a plain [u8; 32] on the
    node, which serde emits as an int array; the Fr fields arrive as hex.
    """

    block_hash: BytesFromHexOrIntArray = Field(description="Hash of the block the ticket was mined on.")
    public_key: BytesFromHexOrIntArray = Field(description="Reward recipient ZK public key (Fr).")
    nonce: BytesFromHexOrIntArray = Field(description="Puzzle solution nonce (Fr).")


class UnknownOpSerializer(LbeSerializer):
    """Fallback for opcodes without a typed serializer.

    Preserves the opcode and raw payload verbatim so unknown (e.g. newly
    introduced) op types never break block ingestion.
    """

    opcode: int
    payload: Optional[Any] = None


OPCODE_TO_SERIALIZER: dict[int, type] = {
    OPCODE_TRANSFER: LedgerOpSerializer,
    OPCODE_CHANNEL_CONFIG: ChannelConfigOpSerializer,
    OPCODE_CHANNEL_INSCRIBE: ChannelInscribeOpSerializer,
    OPCODE_CHANNEL_DEPOSIT: ChannelDepositOpSerializer,
    OPCODE_CHANNEL_WITHDRAW: ChannelWithdrawOpSerializer,
    OPCODE_SDP_DECLARE: SDPDeclareOpSerializer,
    OPCODE_SDP_WITHDRAW: SDPWithdrawOpSerializer,
    OPCODE_SDP_ACTIVE: SDPActiveOpSerializer,
    OPCODE_CLAIM_POW_REWARD: ClaimPowRewardOpSerializer,
}


MantleOpSerializerVariants = Union[
    LedgerOpSerializer,
    ChannelConfigOpSerializer,
    ChannelInscribeOpSerializer,
    ChannelDepositOpSerializer,
    ChannelWithdrawOpSerializer,
    SDPDeclareOpSerializer,
    SDPWithdrawOpSerializer,
    SDPActiveOpSerializer,
    ClaimPowRewardOpSerializer,
    UnknownOpSerializer,
]
_MANTLE_OP_SERIALIZER_CLASSES = tuple(OPCODE_TO_SERIALIZER.values()) + (UnknownOpSerializer,)


def _parse_mantle_op(data: Any) -> MantleOpSerializerVariants:
    if isinstance(data, _MANTLE_OP_SERIALIZER_CLASSES):
        return data
    if isinstance(data, dict) and "opcode" in data:
        opcode = data["opcode"]
        serializer_class = OPCODE_TO_SERIALIZER.get(opcode)
        if serializer_class is None:
            logger.warning(f"No typed serializer for mantle op opcode {opcode}; storing it verbatim.")
            return UnknownOpSerializer.model_validate(data)
        try:
            return serializer_class.model_validate(data["payload"])
        except Exception:
            logger.warning(
                f"Payload for mantle op opcode {opcode} does not match {serializer_class.__name__}; "
                "storing it verbatim.",
                exc_info=True,
            )
            return UnknownOpSerializer.model_validate(data)
    raise ValueError(f"Cannot parse mantle op from {type(data).__name__}.")


MantleOpSerializerField = Annotated[MantleOpSerializerVariants, BeforeValidator(_parse_mantle_op)]
