from typing import Optional

from factorio_sat.factorio_sat.belt_balancer import *
from . import sat_common

class NoSolutionsException(Exception):
    pass

def belt_balancer(
        network: str,
        width: int,
        height: int,
        turn_90: bool = False,
        turn_180: bool = False,
        ungroup_ios: bool = False,
        ungroup_inputs: bool = False,
        ungroup_outputs: bool = False,
        custom: bool = False,
        edge_splitters: bool = False,
        edge_belts: bool = False,
        glue_splitters: bool = False,
        expand_underground: bool = False,
        prevent_mergeable_underground: bool = False,
        prevent_bad_patterns: bool = False,
        prevent_belt_hooks: bool = False,
        prevent_semicircles: bool = False,
        prevent_small_loops: bool = False,
        prevent_underground_hook: bool = False,
        prevent_zigzags: bool = False,
        prevent_belt_parallel_splitter: bool = False,
        break_symmetry: bool = False,
        use_ends: bool = False,
        allow_empty_along_underground: bool = False,
        fast: bool = False,
        aligned: bool = False,
        underground_length: int = 4,
        all: bool = False,
        solver: str = 'Glucose3',
        partial: Optional[str] = None,
        partial_offset: tuple[int, int] = (0, 0),
) -> list[str]:

    if underground_length == -1:
        underground_length = float('inf')

    if edge_splitters and edge_belts:
        raise RuntimeError('--edge-splitters and --edge-belts are mutually exclusive')

    if sum([aligned, turn_90, turn_180, custom]) >= 2:
        raise RuntimeError('--aligned, --90, --180 and --custom are mutually exclusive')

    if break_symmetry and turn_90:
        raise RuntimeError('--break-symmetry and --90 are mutually exclusive')

    if ungroup_ios and turn_180:
        raise RuntimeError('--turn-180 and --ungroup-ios are mutually exclusive')

    if ungroup_inputs and turn_180:
        raise RuntimeError('--turn-180 and --ungroup-inputs are mutually exclusive')

    if ungroup_outputs and turn_180:
        raise RuntimeError('--turn-180 and --ungroup-outputs are mutually exclusive')

    if ungroup_ios:
        ungroup_inputs = True
        ungroup_outputs = True

    network = sat_common.parse_network_str(network)
    network = deduplicate_network(network)

    grid = create_balancer(network, width, height, underground_length)
    grid.prevent_intersection()

    if edge_splitters or fast:
        enforce_edge_splitters(grid, network)
    if edge_belts:
        prevent_double_edge_belts(grid)
    if glue_splitters or fast:
        optimisations.glue_splitters(grid)
        optimisations.glue_partial_splitters(grid)
    if expand_underground or fast:
        optimisations.expand_underground(grid, min_x=1, max_x=grid.width - 2)
    if prevent_mergeable_underground or fast:
        optimisations.prevent_mergeable_underground(grid)
    if break_symmetry:
        optimisations.break_vertical_symmetry(grid)
    if prevent_belt_hooks or prevent_bad_patterns or fast:
        optimisations.prevent_belt_hooks(grid)
    if prevent_semicircles or prevent_bad_patterns or fast:
        optimisations.prevent_semicircles(grid)
    if prevent_small_loops or prevent_bad_patterns or fast:
        optimisations.prevent_small_loops(grid)
    if prevent_underground_hook or prevent_bad_patterns or fast:
        optimisations.prevent_underground_hook(grid)
    if prevent_zigzags or prevent_bad_patterns or fast:
        optimisations.prevent_zigzags(grid)
    if prevent_belt_parallel_splitter or prevent_bad_patterns or fast:
        optimisations.prevent_belt_parallel_splitter(grid)

    grid.enforce_maximum_underground_length()

    if not allow_empty_along_underground:
        optimisations.prevent_empty_along_underground(grid)

    if partial is not None:
        set_nonempty_tiles(grid, partial, partial_offset)

    if turn_90:
        setup_balancer_ends_90(grid, network, not ungroup_inputs, not ungroup_outputs, use_ends)
    elif turn_180:
        setup_balancer_ends_180(grid, network)
    elif custom:
        pass
    else:
        setup_balancer_ends(grid, network, aligned, not ungroup_inputs, not ungroup_outputs, use_ends)

    ans = []

    for solution in grid.itersolve(solver=solver, ignore_colour=True):
        ans.append(json.dumps(solution.tolist()))
        if not all:
            break

    if len(ans) == 0:
        raise NoSolutionsException('No solutions found')

    return ans

if __name__ == '__main__':
    main()