"""Fitted categorical tabular generators and the resampling baseline."""

from collections import defaultdict

import numpy as np

from .specs import canonical_hash


def _cells(rows):
    cells = defaultdict(list)
    for row in rows:
        cells[row["group"], row["label"]].append(row["features"])
    return cells


class CellCopula:
    """Regularized Gaussian copula with empirical discrete marginals per joint cell."""

    def __init__(self, rows, feature_names):
        from scipy.stats import norm, rankdata

        self.features = tuple(feature_names)
        self.models = {}
        for key, records in _cells(rows).items():
            if len(records) < 5:
                continue
            values = np.array([[row[name] for name in self.features] for row in records])
            ranks = np.column_stack([
                rankdata(np.unique(values[:, index], return_inverse=True)[1], method="average")
                for index in range(values.shape[1])
            ])
            gaussian = norm.ppf((ranks - 0.5) / len(values))
            centered = gaussian - gaussian.mean(axis=0)
            length = np.linalg.norm(centered, axis=0)
            scale = np.divide(centered, length, out=np.zeros_like(centered), where=length > 0)
            correlation = scale.T @ scale
            np.fill_diagonal(correlation, 1)
            shrink = len(values) / (len(values) + 20)
            covariance = shrink * correlation + (1 - shrink) * np.eye(len(self.features))
            self.models[key] = (np.sort(values, axis=0), covariance)

    def sample(self, group, label, count, seed):
        from scipy.stats import norm

        key = (group, label)
        if key not in self.models:
            raise ValueError(f"copula needs at least 5 observed fit rows in cell {key}")
        marginals, covariance = self.models[key]
        scores = np.random.default_rng(seed).multivariate_normal(
            np.zeros(len(self.features)), covariance, size=count
        )
        ranks = np.minimum((norm.cdf(scores) * len(marginals)).astype(int), len(marginals) - 1)
        return [
            dict(zip(self.features, marginals[rank, np.arange(len(self.features))].tolist()))
            for rank in ranks
        ]


class CellResampler:
    def __init__(self, rows):
        self.cells = _cells(rows)

    def sample(self, group, label, count, seed):
        records = self.cells.get((group, label))
        if not records:
            raise ValueError(f"no observed fit records in cell {(group, label)}")
        return [records[index].copy() for index in np.random.default_rng(seed).integers(len(records), size=count)]


class CellCTGAN:
    """Fit once per fold and reject draws that do not satisfy the requested cell."""

    def __init__(self, rows, feature_names, seed, epochs):
        try:
            import pandas as pd
            import torch
            from ctgan import CTGAN
        except ModuleNotFoundError as exc:
            raise ValueError("Install Haki Africa with the gan extra to run CTGAN") from exc

        self.features = tuple(feature_names)
        records = []
        self.support = {}
        for cell, items in _cells(rows).items():
            code = canonical_hash(cell)
            self.support[cell] = (code, len(items))
            records.extend({**item, "_haki_cell": code} for item in items)
        self.training_size = len(records)
        self.torch = torch
        import inspect

        device_kw = {"enable_gpu": False} if "enable_gpu" in inspect.signature(CTGAN).parameters else {"cuda": False}
        self.model = CTGAN(
            epochs=epochs, batch_size=100, pac=5, embedding_dim=32,
            generator_dim=(64, 64), discriminator_dim=(64, 64), verbose=False, **device_kw,
        )
        self.model.set_random_state(seed)
        previous_threads = torch.get_num_threads()
        try:
            torch.set_num_threads(1)
            self.model.fit(pd.DataFrame.from_records(records), discrete_columns=[*self.features, "_haki_cell"])
        finally:
            torch.set_num_threads(previous_threads)

    def sample(self, group, label, count, seed):
        key = (group, label)
        if key not in self.support or self.support[key][1] < 5:
            raise ValueError(f"CTGAN needs at least 5 observed fit rows in cell {key}")
        code, source_count = self.support[key]
        self.model.set_random_state(seed)
        rows = []
        previous_threads = self.torch.get_num_threads()
        try:
            self.torch.set_num_threads(1)
            for _ in range(16):
                remaining = count - len(rows)
                size = min(4000, max(200, int(2 * remaining * self.training_size / source_count)))
                batch = self.model.sample(size, condition_column="_haki_cell", condition_value=code)
                matching = batch.loc[batch["_haki_cell"] == code, list(self.features)]
                rows.extend(matching.head(remaining).to_dict(orient="records"))
                if len(rows) == count:
                    return rows
        finally:
            self.torch.set_num_threads(previous_threads)
        raise ValueError(f"CTGAN fulfilled {len(rows)} of {count} requested rows for cell {key}")


def fit_generator(kind, rows, feature_names, *, seed=42, epochs=100):
    """Fit on records carrying group, binary label, and categorical feature values."""
    if kind == "resampling":
        return CellResampler(rows)
    if kind == "copula":
        return CellCopula(rows, feature_names)
    if kind == "ctgan":
        return CellCTGAN(rows, feature_names, seed, epochs)
    raise ValueError(f"unsupported fitted generator: {kind}")


def sample_fitted(generator, counts, *, seed=42):
    """Return exact joint-cell draws through a fitted generator and its count audit."""
    rows = []
    cells = []
    for (group, label), requested in sorted(counts.items()):
        if label not in (0, 1) or type(requested) is not int or requested < 0:
            raise ValueError("counts must map (group, binary label) to nonnegative integers")
        cell_seed = int(canonical_hash((seed, group, label))[:8], 16)
        values = generator.sample(group, label, requested, cell_seed) if requested else []
        if len(values) != requested:
            raise ValueError(f"requested {requested} rows for {(group, label)}, received {len(values)}")
        rows.extend({"group": group, "label": label, "features": row} for row in values)
        cells.append({"group": group, "label": label, "requested": requested, "achieved": len(values)})
    origin = "observed_resampled" if isinstance(generator, CellResampler) else "synthetic_fitted"
    return rows, {"row_origin": origin, "seed": seed, "cells": cells}
