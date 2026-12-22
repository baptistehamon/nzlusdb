"""Wheat NIR Computation Parameters."""

import click

from nzlusdb.core.nir import KcParameters, compute_windspd_hursmin_mean

__all__ = ["wheat_kc_params"]

wheat_kc_params = KcParameters(
    start_date="05-15",
    stage_values={"init": 0.4, "mid": 1.15, "end": 0.25},
    stage_lengths={"init": 30, "dev": 140, "mid": 50, "end": 30},
    height=1,
    freq="YS-MAY",
)


@click.command()
@click.option(
    "-res",
    "--resolution",
    multiple=True,
    default=("5km", "1km"),
    type=click.Choice(["5km", "1km"]),
    show_default=True,
)
@click.option(
    "--overwrite",
    is_flag=True,
    default=False,
    help="Overwrite existing files.",
    show_default=True,
)
def compute(resolution: str | list[str], overwrite: bool) -> None:
    """Compute wind speed and minimum relative humidity for Kc adjustment for wheat."""
    compute_windspd_hursmin_mean(wheat_kc_params, resolution=resolution, overwrite=overwrite)


if __name__ == "__main__":
    compute()
