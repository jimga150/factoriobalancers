from enum import Enum

import z3

from factoriobalancers import common
from factoriobalancers.Node import Node
from factoriobalancers.UniqueIDObj import UniqueIDObj

logger = common.setup_logger(__name__)


class ColorStrategy(Enum):
    PRIORITY = 0
    BACKPRESSURE = 1
    FLOW = 2


class Belt(UniqueIDObj):
    max_belt_val = common.ext_var_quant_denom if common.use_quant_ext_vars else 1

    def __init__(
        self,
        source: Node,
        dest: Node,
        source_priority: bool = False,
        dest_priority: bool = False,
    ):

        super().__init__()

        self.source = source
        self.dest = dest

        # is the source node prioritizing this output
        self.source_priority = source_priority

        # is the destination node prioritizing this input
        self.dest_priority = dest_priority

        # used for all belts
        self.flow = 0
        self.backpressure = False

        # used for IOs only
        self.supply = 0
        self.demand = Belt.max_belt_val

    def __str__(self):
        return f"{self.source}->{self.dest} ({self.id})"

    def is_input(self) -> bool:
        return self.source.is_input

    def is_output(self) -> bool:
        return self.dest.is_output

    def flow_capped(self) -> bool:
        return self.backpressure or self.flow == Belt.max_belt_val 

    def varname(self):
        return f"{self.source}_to_{self.dest}_{str(hash(self))[-4:]}"

    def flow_var(self):
        # as a fraction of the belts total capacity
        # the rate of items flowing through the belt
        return z3.Real(self.varname() + "_f")

    def backpressure_var(self):
        # true = destination is pushing back on the flow rate
        return z3.Bool(self.varname() + "_b")

    def flow_capped_var(self):
        # true = flow cannot increase on this belt, either becaue of backpressure or because the flow is at the belt's limit
        return z3.Bool(self.varname() + "_c")

    def get_label(self) -> str:
        c = "-" if self.flow_capped() else ""
        s = f"S: {common.frac_str(self.supply)}, " if self.is_input() else ""
        d = f", D: {common.frac_str(self.demand)}" if self.is_output() else ""
        return f"({s}F: {common.frac_str(self.flow)}{c}{d})"

    def get_color(self, strat: ColorStrategy = ColorStrategy.PRIORITY) -> str:

        if strat == ColorStrategy.BACKPRESSURE:
            if self.backpressure:
                return "red"
            if self.flow == Belt.max_belt_val:
                return "black"
            return "green"

        if strat == ColorStrategy.FLOW:
            hue = (
                0.5 - 0.5 * self.flow / Belt.max_belt_val
            )  # start at 0.5 (cyan) for 0 flow, move towards 0 (red) as flow increases
            return f"{hue} 0.75 0.75"

        if strat == ColorStrategy.PRIORITY:
            if self.source_priority and self.dest_priority:
                return "green"
            if self.source_priority:
                return "red"
            if self.dest_priority:
                return "blue"

        return "black"

    def supply_var(self):
        if not self.is_input():
            raise RuntimeError(f"{self} is not an input belt, and only input belts have supply")
        return z3.Real(self.varname() + "_s")

    def demand_var(self):
        if not self.is_output():
            raise RuntimeError(f"{self} is not an output belt, and only output belts have demand")
        return z3.Real(self.varname() + "_d")

    def populate_solver(self, solver: z3.Solver):

        if self.is_input():
            logger.debug("Input belt")

            # supply must be between 0 and max belt val
            solver.assert_and_track(
                self.supply_var() >= 0,
                f"{self.varname()}_s_gte_0",
            )
            solver.assert_and_track(
                self.supply_var() <= Belt.max_belt_val,
                f"{self.varname()}_s_lte_{Belt.max_belt_val}",
            )

            # belt must have flow <= supply
            solver.assert_and_track(
                self.flow_var() <= self.supply_var(),
                f"{self.varname()}_f_lte_s",
            )

            # If flow < supply, belt must have backpressure
            solver.assert_and_track(
                z3.Implies(self.flow_var() < self.supply_var(), self.backpressure_var()),
                f"{self.varname()}_f_lt_s_impl_b",
            )

        if self.is_output():
            logger.debug("Output belt")

            # demand must be between 0 and max belt val
            solver.assert_and_track(
                self.demand_var() >= 0,
                f"{self.varname()}_d_gte_0",
            )
            solver.assert_and_track(
                self.demand_var() <= Belt.max_belt_val,
                f"{self.varname()}_d_lte_{Belt.max_belt_val}",
            )

            # belt must have flow <= demand
            solver.assert_and_track(
                self.flow_var() <= self.demand_var(),
                f"{self.varname()}_f_lte_d",
            )

            # we can say the output belt has backpressure, but only if flow == demand
            solver.assert_and_track(
                z3.Implies(self.backpressure_var(), self.flow_var() == self.demand_var()),
                f"{self.varname()}_b_impl_f_eq_d",
            )

        # cap flow between [0, max val]
        solver.assert_and_track(
            self.flow_var() <= Belt.max_belt_val,
            f"{self.varname()}_f_lte_{Belt.max_belt_val}",
        )
        solver.assert_and_track(
            self.flow_var() >= 0, f"{self.varname()}_f_gte_0"
        )

        # backpressure and a flow being at the max rate are exclusive states
        solver.assert_and_track(
            z3.Implies(self.backpressure_var(), self.flow_var() != Belt.max_belt_val),
            f"{self.varname()}_b_impl_not_max",
        )

        # set flow capped expression (backpressure or flow at belt limit)
        solver.assert_and_track(
            self.flow_capped_var() == z3.Or(self.backpressure_var(), self.flow_var() == Belt.max_belt_val),
            f"{self.varname()}_c_expr",
        )
