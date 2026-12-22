"""Citrus NIR Computation Parameters."""

import click

from nzlusdb.core.nir import KcParameters, compute_windspd_hursmin_mean

__all__ = ["citrus_kc_params"]

citrus_kc_params = KcParameters(
    start_date="07-01",
    stage_values={"init": 0.8, "mid": 0.8, "end": 0.8},
    stage_lengths={"init": 60, "dev": 90, "mid": 120, "end": 95},
    height=3,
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
    """Compute wind speed and minimum relative humidity for Kc adjustment for citrus."""
    compute_windspd_hursmin_mean(citrus_kc_params, resolution=resolution, overwrite=overwrite)


if __name__ == "__main__":
    compute()
