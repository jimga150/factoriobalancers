import z3

from factoriobalancers import common
from factoriobalancers.Belt import Belt

logger = common.setup_logger(__name__)


class Splitter:

    def __init__(self, inputs: list[Belt], outputs: list[Belt]):
        self.inputs = inputs
        self.outputs = outputs

        assert len(self.inputs) <= 2, f"Splitter has {len(self.inputs)} inputs"
        assert len(self.outputs) <= 2, f"Splitter has {len(self.outputs)} outputs"

        if len(self.inputs) > 0:
            self.node = self.inputs[0].dest
        else:
            assert len(self.outputs) > 0
            self.node = self.outputs[0].source

        for belt in self.outputs:
            assert belt.source == self.node

        for node in self.inputs:
            assert node.dest == self.node

    def __str__(self):
        return str(self.node)

    def get_flow(self) -> float:
        if self.is_input_proxy():
            return self.outputs[0].flow
        return sum([x.flow for x in self.outputs])

    def is_input_proxy(self):
        return self.node.is_input

    def is_output_proxy(self):
        return self.node.is_output

    def populate_solver(self, solver: z3.Solver):

        if self.is_input_proxy() or self.is_output_proxy():
            logger.debug("Proxy, skipping...")
            return

        logger.debug("Internal Splitter")

        num_inputs = len(self.inputs)
        num_outputs = len(self.outputs)

        total_input_flow_var = z3.Sum([belt.flow_var() for belt in self.inputs])
        total_output_flow_var = z3.Sum([belt.flow_var() for belt in self.outputs])

        # total input flow = total output flow
        solver.assert_and_track(
            z3.Sum(total_input_flow_var) == total_output_flow_var,
            f"{str(self)}_f_io_eq",
        )

        input_backpressure_vars = [belt.backpressure_var() for belt in self.inputs]
        output_flow_capped_vars = [belt.flow_capped_var() for belt in self.outputs]

        # if either input has backpressure, then it must be due to all outputs being flow capped (important distinction)
        #   e.g. belts only get backpressure if there's nowhere to put the remaining flow (could be from belt limits)
        #   this has nothing to do with an input being at its belt limit, since that limit only exists in the belt and isnt seen downstream of it
        solver.assert_and_track(
            z3.Implies(z3.Or(input_backpressure_vars), z3.And(output_flow_capped_vars)),
            f"{str(self)}_in_any_b_impl_all_out_c",
        )

        input_flow_capped_vars = [belt.flow_capped_var() for belt in self.inputs]
        # if both outputs are flow capped, then one input must also be flow capped
        #   otherwise why would the outputs both be capped
        solver.assert_and_track(
            z3.Implies(z3.And(output_flow_capped_vars), z3.Or(input_flow_capped_vars)),
            f"{str(self)}_all_out_c_impl_any_in_c",
        )

        if num_inputs == 2:

            has_priority_input = any([x.dest_priority for x in self.inputs])

            if has_priority_input:
                logger.debug("Has priority input")
                # if the priority input has backpressure, the other one must be at 0
                # other necessary properties result from flow IO equality
                priority_belt = next(x for x in self.inputs if x.dest_priority)
                nonpriority_belt = next(x for x in self.inputs if not x.dest_priority)
                solver.assert_and_track(
                    z3.Implies(priority_belt.backpressure_var(), nonpriority_belt.flow_var() == 0),
                    f"{str(self)}_pri_i"
                )
            else:
                logger.debug("No priority input")
                # an input with backpressure must flow at least as much as the other input
                # note this isnt "flow cap"--we're talking about the backpressure from the splitter.
                # from the splitter's perspective, the max flow of an input is an upstream constraint and not something it has to curtail to
                for in1_idx, in2_idx in [(0, 1), (1, 0)]:
                    in1 = self.inputs[in1_idx]
                    in2 = self.inputs[in2_idx]
                    solver.assert_and_track(
                        z3.Implies(in1.backpressure_var(), in1.flow_var() >= in2.flow_var()),
                        f"{str(self)}_{in1}_nonpri_i_b_impl_f_min",
                    )

                # if the input flows are equal, their backpressure statuses must also be equal
                solver.assert_and_track(
                    z3.Implies(self.inputs[0].flow_var() == self.inputs[1].flow_var(), self.inputs[0].backpressure_var() == self.inputs[1].backpressure_var()),
                    f"{str(self)}_nonpri_i_f_eq_impl_b_eq",
                )

        else:
            assert num_inputs == 1
            logger.debug("Only one input connected, skipping input relational rules")

        if num_outputs == 2:

            has_priority_output = any(x.source_priority for x in self.outputs)

            if has_priority_output:
                logger.debug("Has priority output")
                # if the priority output isnt capped, the other one must be at 0
                # other necessary properties result from flow IO equality
                priority_belt = next(x for x in self.outputs if x.source_priority)
                nonpriority_belt = next(x for x in self.outputs if not x.source_priority)
                solver.assert_and_track(
                    z3.Implies(priority_belt.flow_capped_var() == False, nonpriority_belt.flow_var() == 0),  # noqa: E712
                    f"{str(self)}_pri_o"
                )
            else:
                logger.debug("No priority output")
                # an output whose flow is not capped flows at least as much as the other output
                # can't use backpressure, since outputs may have different flow maximums
                for out1_idx, out2_idx in [(0, 1), (1, 0)]:
                    out1 = self.outputs[out1_idx]
                    out2 = self.outputs[out2_idx]
                    solver.assert_and_track(
                        z3.Implies(out1.flow_capped_var() == False, out1.flow_var() >= out2.flow_var()),  # noqa: E712
                        f"{str(self)}_{out1}_nonpri_o",
                    )

        else:
            assert num_outputs == 1
            logger.debug("Only one output connected, skipping output relational rules")
