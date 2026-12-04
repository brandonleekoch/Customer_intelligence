"""Exploratory baseline-adjusted estimates and omnibus interaction tests."""

import warnings

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from patsy import build_design_matrices
from scipy.special import expit
from scipy.stats import chi2, norm
from statsmodels.genmod.families import Binomial
from statsmodels.tools.sm_exceptions import (
    PerfectSeparationError,
    PerfectSeparationWarning,
)

from customer_intelligence.experimentation.inference import BASELINES


def analysis_frame(frame: pd.DataFrame, outcome: str) -> pd.DataFrame:
    """Allow only assigned arm, outcome and assignment-time factors into a model."""
    if outcome not in ("activated", "events_30"):
        raise ValueError(f"Unsupported adjusted outcome: {outcome}")
    data = frame.loc[:, [outcome, "variant", *BASELINES]].dropna().copy()
    data[outcome] = data[outcome].astype(float)
    data["treated"] = data.pop("variant").eq("treatment").astype(int)
    data["cohort"] = data.cohort.astype(str)
    return data


def _fit_logit(formula: str, data: pd.DataFrame, cov_type: str = "nonrobust"):
    with warnings.catch_warnings():
        warnings.simplefilter("error", PerfectSeparationWarning)
        model = smf.glm(formula, data=data, family=Binomial()).fit(cov_type=cov_type)
    if not model.converged:
        raise ValueError("Logistic regression did not converge.")
    return model


def adjusted(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Standardize predicted activation and compare robust OLS event means."""
    estimates, interactions = [], []
    baseline = " + ".join(f"C({column})" for column in BASELINES)
    for outcome in ("activated", "events_30"):
        data = analysis_frame(frame, outcome)
        formula = f"{outcome} ~ treated + {baseline}"
        try:
            if data.treated.nunique() < 2 or data[outcome].nunique() < 2:
                raise ValueError("Insufficient variation")
            if outcome == "activated":
                model = _fit_logit(formula, data, "HC1")
                design = model.model.data.design_info
                x1 = np.asarray(
                    build_design_matrices([design], data.assign(treated=1))[0]
                )
                x0 = np.asarray(
                    build_design_matrices([design], data.assign(treated=0))[0]
                )
                p1, p0 = expit(x1 @ model.params), expit(x0 @ model.params)
                effect = float((p1 - p0).mean())
                gradient = (
                    x1 * (p1 * (1 - p1))[:, None] - x0 * (p0 * (1 - p0))[:, None]
                ).mean(axis=0)
                se = float(np.sqrt(gradient @ model.cov_params() @ gradient))
                method = "Logistic standardization (HC1 delta interval)"
            else:
                model = smf.ols(formula, data=data).fit(cov_type="HC3")
                effect, se = model.params["treated"], model.bse["treated"]
                method = "Linear regression (HC3)"
            margin = norm.ppf(0.975) * se
            if not np.isfinite([effect, margin]).all():
                raise ValueError("Nonfinite effect or uncertainty")
            estimates.append(
                (outcome, len(data), effect, effect - margin, effect + margin, method)
            )
        except (
            ValueError,
            np.linalg.LinAlgError,
            PerfectSeparationError,
            PerfectSeparationWarning,
        ) as exc:
            estimates.append(
                (outcome, len(data), None, None, None, f"Unavailable: {exc}")
            )

    data = analysis_frame(frame, "activated")
    base_formula = f"activated ~ treated + {baseline}"
    for dimension in BASELINES:
        try:
            if (
                data.groupby(dimension).treated.nunique().min() != 2
                or data.activated.nunique() < 2
            ):
                raise ValueError("Insufficient cell variation")
            stratum_variation = data.groupby([dimension, "treated"]).activated.nunique()
            if stratum_variation.min() < 2:
                raise ValueError(
                    "Insufficient outcome variation within a stratum and arm"
                )
            null = _fit_logit(base_formula, data)
            alt = _fit_logit(f"{base_formula} + treated:C({dimension})", data)
            df = int(alt.df_model - null.df_model)
            p_value = (
                float(chi2.sf(max(0, 2 * (alt.llf - null.llf)), df)) if df > 0 else None
            )
            interactions.append((dimension, df, p_value))
        except (
            ValueError,
            np.linalg.LinAlgError,
            PerfectSeparationError,
            PerfectSeparationWarning,
        ):
            interactions.append((dimension, None, None))
    return pd.DataFrame(
        estimates, columns=["outcome", "n", "effect", "lower", "upper", "method"]
    ), pd.DataFrame(interactions, columns=["covariate", "degrees_freedom", "p_value"])
