"""Current-customer behavioral segmentation independent of predicted risk and labels."""

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import StandardScaler

from customer_intelligence.models.training import SEED

CLUSTER_FEATURES = (
    "event_rate",
    "active_day_rate",
    "tenure_days",
    "failure_rate_history",
    "ticket_rate",
)


def segment(
    current: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame], dict]:
    """Fit K-means on behavior and select by silhouette with a minimum size criterion."""
    if len(current) < 4:
        raise ValueError("Segmentation needs at least four current customers.")
    enriched = current.assign(
        active_day_rate=current.active_days / current.exposure_days,
        ticket_rate=30 * current.tickets_3m / current.exposure_3m,
    )
    x = enriched.loc[:, CLUSTER_FEATURES].fillna(0)
    scaler = StandardScaler()
    z = scaler.fit_transform(x)
    rng = np.random.default_rng(SEED)
    sample = rng.choice(len(z), min(1500, len(z)), replace=False)
    evaluations, models = [], {}
    for k in range(2, min(6, len(z) - 1) + 1):
        km = KMeans(n_clusters=k, n_init=12, random_state=SEED).fit(z)
        sizes = np.bincount(km.labels_, minlength=k)
        if sizes.min() == 0 or len(np.unique(km.labels_[sample])) < 2:
            continue
        silhouette = silhouette_score(z[sample], km.labels_[sample])
        stability = np.mean(
            [
                adjusted_rand_score(
                    km.labels_,
                    KMeans(n_clusters=k, n_init=12, random_state=seed).fit_predict(z),
                )
                for seed in (SEED + 1, SEED + 2, SEED + 3)
            ]
        )
        evaluations.append(
            (k, silhouette, km.inertia_, sizes.min() / len(z), stability)
        )
        models[k] = km
    table = pd.DataFrame(
        evaluations,
        columns=["k", "silhouette", "inertia", "min_share", "mean_seed_ari"],
    )
    eligible = table.loc[table.min_share.ge(0.05)]
    if eligible.empty:
        raise ValueError(
            "No segment count meets the prespecified minimum size criterion."
        )
    k = int(
        eligible.sort_values(["silhouette", "k"], ascending=[False, True]).iloc[0].k
    )
    model = models[k]
    labels = model.labels_ + 1
    pca = PCA(n_components=2)
    xy = pca.fit_transform(z)
    assignments = pd.DataFrame(
        {
            "customer_id": current.customer_id.to_numpy(),
            "cutoff": current.cutoff.to_numpy(),
            "segment": labels,
            "pc1": xy[:, 0],
            "pc2": xy[:, 1],
        }
    )
    profiles = (
        enriched.assign(segment=labels)
        .groupby("segment")[list(CLUSTER_FEATURES)]
        .mean()
        .reset_index()
    )
    tables = {
        "cluster_selection": table.assign(selected=table.k.eq(k)),
        "cluster_behavior": profiles,
        "cluster_pca": assignments.iloc[sample]
        .loc[:, ["segment", "pc1", "pc2"]]
        .reset_index(drop=True),
    }
    return (
        assignments,
        tables,
        {
            "scaler": scaler,
            "model": model,
            "pca": pca,
            "features": CLUSTER_FEATURES,
            "pca_variance": pca.explained_variance_ratio_.tolist(),
        },
    )


def profile_scores(
    assignments: pd.DataFrame, scores: pd.DataFrame, behavior: pd.DataFrame
) -> tuple:
    """Join predicted risk and revenue for description only after fitting K-means."""
    combined = assignments.merge(
        scores, on=["customer_id", "cutoff"], validate="one_to_one"
    )
    profile = (
        combined.groupby("segment", as_index=False)
        .agg(
            customers=("customer_id", "size"),
            mean_risk=("probability", "mean"),
            total_mrr=("monthly_price", "sum"),
            expected_mrr_exposure=("mrr_exposure", "sum"),
            prioritized=("prioritized", "sum"),
        )
        .merge(behavior, on="segment", validate="one_to_one")
    )
    plan_mix = combined.groupby(["segment", "plan"], as_index=False).size()
    plan_mix["share"] = plan_mix["size"] / plan_mix.groupby("segment")[
        "size"
    ].transform("sum")
    return combined, profile, plan_mix
