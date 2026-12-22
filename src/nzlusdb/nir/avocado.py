"""Avocado NIR Computation Parameters."""

import click

from nzlusdb.core.nir import KcParameters, compute_windspd_hursmin_mean

__all__ = ["avocado_kc_params"]

avocado_kc_params = KcParameters(
    start_date="10-01",
    stage_values={"init": 0.6, "mid": 0.85, "end": 0.75},
    stage_lengths={"init": 20, "dev": 70, "mid": 90, "end": 30},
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
    """Compute wind speed and minimum relative humidity for Kc adjustment for avocado."""
    compute_windspd_hursmin_mean(avocado_kc_params, resolution=resolution, overwrite=overwrite)


if __name__ == "__main__":
    compute()
