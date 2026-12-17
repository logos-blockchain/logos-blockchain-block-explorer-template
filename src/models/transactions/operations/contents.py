from enum import Enum
from typing import Any, List, Literal, Optional

from pydantic import Field

from core.models import LbeSchema
from core.types import HexBytes


class LbeContent(LbeSchema):
    type: str


class LedgerTransfer(LbeContent):
    type: Literal["LedgerTransfer"] = "LedgerTransfer"
    inputs: List[HexBytes]
    outputs: List[HexBytes]
    commitment_merkle_root: HexBytes
    excess_value: int


class ChannelStep(LbeSchema):
    inputs: List[HexBytes]
    outputs: List[HexBytes]
    commitment_merkle_root: HexBytes
    inscription: HexBytes


class ChannelInscribe(LbeContent):
    type: Literal["ChannelInscribe"] = "ChannelInscribe"
    channel_id: HexBytes
    inscription: HexBytes
    parent: HexBytes
    signer: HexBytes
    mini_blocks: List[List[ChannelStep]] = Field(default_factory=list)


class ChannelConfig(LbeContent):
    type: Literal["ChannelConfig"] = "ChannelConfig"
    channel: HexBytes
    parent: HexBytes
    keys: List[HexBytes]
    posting_timeframe: int
    posting_timeout: int
    configuration_threshold: int


class ChannelDeposit(LbeContent):
    type: Literal["ChannelDeposit"] = "ChannelDeposit"
    channel_id: HexBytes
    inputs: List[HexBytes]
    outputs: List[HexBytes]
    commitment_merkle_root: HexBytes
    excess_value: int
    metadata: HexBytes


class ChannelWithdraw(LbeContent):
    type: Literal["ChannelWithdraw"] = "ChannelWithdraw"
    channel_id: HexBytes
    inputs: List[HexBytes]
    outputs: List[HexBytes]
    commitment_merkle_root: HexBytes


class SDPDeclareServiceType(Enum):
    BN = "BN"


class SDPDeclare(LbeContent):
    type: Literal["SDPDeclare"] = "SDPDeclare"
    service_type: SDPDeclareServiceType
    locators: List[str]
    provider_id: HexBytes
    zk_id: HexBytes
    note_pk: HexBytes
    note_stake_pk: HexBytes
    inputs: List[HexBytes]
    commitment_merkle_root: HexBytes
    amount: int


class SDPWithdraw(LbeContent):
    type: Literal["SDPWithdraw"] = "SDPWithdraw"
    declaration_id: HexBytes
    service_note_nullifier: HexBytes
    outputs: List[HexBytes]
    excess_value: int


class SDPActive(LbeContent):
    type: Literal["SDPActive"] = "SDPActive"
    declaration_id: HexBytes
    nonce: int
    metadata: Optional[Any] = None


class ClaimPowReward(LbeContent):
    """Redeems a proof-of-work reward ticket. Carries no proof."""

    type: Literal["ClaimPowReward"] = "ClaimPowReward"
    block_hash: HexBytes
    public_key: HexBytes
    nonce: HexBytes


class UnknownOp(LbeContent):
    """Fallback for mantle ops without a typed model (same approach as #19).

    Preserves the opcode and raw payload verbatim so new node op types never
    break block ingestion; typed support can be added later.
    """

    type: Literal["UnknownOp"] = "UnknownOp"
    opcode: int
    raw_payload: Optional[Any] = None


OperationContent = (
    LedgerTransfer
    | ChannelInscribe
    | ChannelConfig
    | ChannelDeposit
    | ChannelWithdraw
    | SDPDeclare
    | SDPWithdraw
    | SDPActive
    | ClaimPowReward
    | UnknownOp
)
