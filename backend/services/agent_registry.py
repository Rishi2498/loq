from agents.fix_agent import FixerAgent
from agents.installer_agent import InstallerAgent
from agents.scaffold_agent import ScaffoldAgent
from agents.test_fix_agent import TestFixAgent
from agents.git_recovery_agent import GitRecoveryAgent
from agents.docker_repair_agent import DockerRepairAgent


class AgentRegistry:
    """
    Central registry for all LoqAI agents.
    """

    def __init__(self, services):

        self.services = services

        self.registry = {

            "Fixer": FixerAgent(self.services),

            "Installer": InstallerAgent(self.services),

            "Scaffold": ScaffoldAgent(self.services),

            "TestFix": TestFixAgent(self.services),

            "GitRecovery": GitRecoveryAgent(self.services),

            "DockerRepair": DockerRepairAgent(self.services),

        }

    # ----------------------------------------------------

    def get(self, name):

        return self.registry.get(name)

    # ----------------------------------------------------

    def all(self):

        return self.registry