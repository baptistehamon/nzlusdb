"""Grapevines NIR Computation Parameters."""

import click

from nzlusdb.core.nir import KcParameters, compute_windspd_hursmin_mean

__all__ = ["grapevines_kc_params"]

grapevines_kc_params = KcParameters(
    start_date="10-01",
    stage_values={"init": 0.3, "mid": 0.7, "end": 0.45},
    stage_lengths={"init": 30, "dev": 60, "mid": 40, "end": 80},
    height=2,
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
    """Compute wind speed and minimum relative humidity for Kc adjustment for grapevines."""
    compute_windspd_hursmin_mean(grapevines_kc_params, resolution=resolution, overwrite=overwrite)


if __name__ == "__main__":
    compute()
