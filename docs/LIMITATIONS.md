# Known Limitations — QuantumGraph AML

1. **Dataset Modes (Synthetic Default + Sampled IBM HI-Small):**
   - The default startup dataset is `SyntheticDataProvider` (`10,000` txns) for fast demo startup (`SYNTHETIC DATA — GENERATED FOR DEMONSTRATION AND EXPERIMENTATION`).
   - Switching to `IBMAmlDataProvider` streams and validates all `5,078,345` rows of `HI-Small_Trans.csv` (`~106s` uncached, `<0.5s` cached) and extracts a `10,000–100,000`-row working sample (`50,000` default) so 16 GB RAM CPU graph/ML operations stay responsive.

2. **Window-Duration Threshold Shift Under Extreme Class Imbalance:**
   - Because `FeatureSets` computes cumulative account counts independently inside `train_df` (`70%`) and `test_df` (`30%`), `positive_preserving` vs `stratified` (`0.102%` prevalence) IBM chronological splits can shift raw degree/count thresholds, lowering test recall (`0.000–0.113` on RF/GB/LR) even when ROC-AUC is `0.78–0.84`.

3. **IBM HI-Small Temporal Tail Shift & Pattern Coverage Limits:**
   - Although IBM HI-Small models realistic banking entities and multi-currency graphs, it is an academic AML benchmark (`5,177` positives across `5.07M` rows) whose final 8 days (`Sept 11–18`, `1,108` rows) contain `59%` positives because background normal flows stop after `Sept 10`.
   - Our 7 heuristic detectors (`PATTERN_CFG`) recover `15.5%` of IBM labelled positives (`51.2%` precision; `48.9%` of `SCATTER-GATHER`, `42.5%` of `FAN-IN`) because IBM laundering patterns span longer windows/smaller degrees than synthetic defaults and include unmapped topologies (`STACK`, `BIPARTITE`, `RANDOM`).

4. **Local CPU Quantum Simulation Only:**
   - All Quantum Lab, Subnetwork Quantum Analysis, and Target Comparison runs execute on classical CPU simulators (`Qiskit Aer SamplerV2` and `FidelityStatevectorKernel`), not physical quantum hardware.

5. **Small Simulation Sizes & Qubit Limits:**
   - Quantum experiments are intentionally bounded to `2–6` qubits, `20–240` training samples, and `20–200` test samples using positive-enriched subsampling and PCA compression so CPU simulations complete in seconds rather than hours.

6. **No Demonstrated Quantum Advantage:**
   - In recorded experiments (`QEXP-20261202-022746-C991`), classical baselines (`Classical SVM-RBF` PR-AUC `1.000`, `Random Forest` PR-AUC `0.988`) outperform `Quantum Kernel SVM` (`0.632`) and `VQC` (`0.604`), while the `Hybrid Quantum-Classical` model achieves `0.972`. No quantum speedup or superiority is claimed.

7. **Retrospective Windowed Features & Dev-Grade Infrastructure:**
   - Windowed graph features use full-window activity (retrospective batch screening rather than strict causal event-by-event streaming).
   - No authentication, multi-user RBAC, or distributed task queue is included in this hackathon prototype.
