from pydantic import Field

from core.models import LbeSerializer
from models.header.proof_of_leadership import Groth16ProofOfLeadership, ProofOfLeadership
from node.api.serializers.fields import BytesFromHex


class Groth16LeaderProofSerializer(LbeSerializer):
    entropy_contribution: BytesFromHex = Field(description="Fr integer.")
    proof: BytesFromHex = Field(description="Groth16 proof bytes (128B) in hex format.")
    reward_commitment: BytesFromHex = Field(description="Commitment to the leader's reward note.")
    reward_value: int = Field(description="Value of the leader's reward.")

    def into_proof_of_leadership(self) -> ProofOfLeadership:
        return Groth16ProofOfLeadership.model_validate(
            {
                "entropy_contribution": self.entropy_contribution,
                "proof": self.proof,
                "reward_commitment": self.reward_commitment,
                "reward_value": self.reward_value,
            }
        )


# Only one proof variant exists today. When a second one lands, turn this into a
# discriminated Union.
ProofOfLeadershipSerializerField = Groth16LeaderProofSerializer
