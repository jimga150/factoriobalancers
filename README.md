# Factorio balancer generator
Generates balancers for Factorio. Using a combination of pre-cached balancers and Factorio-SAT in order to handle portions of balancers and then construct larger balancers from the smaller ones, this generator scales very well.

## Features
- Balancer blueprint generation
  - NxM
  - TU (Throughput Unlimited)
  - Universal (in progress)
- Balancer analysis
  - Partial/full input/output balancer
  - Partial/full TU

## TODO
- make balancer blueprints
  - generate universal NxM balancers by applying universal method to NxM balancers
    - make tap extractor
      - clean up taps
      - BalancerBlueprint.make_tap_loop
- make loopback algorithm check for ability to use undergrounds to path through without adding height
- make redistributors (just TU, no balance necessary)
- generate balancer networks
  - generalize IO saturation expressions and common TU/partial TU stuff
- add blueprint -> network conversion (network parsing)
  - handle belt weaving
  - handle lane interactions
- make actual UI
  - make buttons to start proofs
- make it more obvious why a blank image is blank (FactorioNotFoundException)
- cache NxM balancers?