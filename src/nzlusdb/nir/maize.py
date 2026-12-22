"""Maize NIR Computation Parameters."""

import click

from nzlusdb.core.nir import KcParameters, compute_windspd_hursmin_mean

__all__ = ["maize_kc_params"]

maize_kc_params = KcParameters(
    start_date="09-01",
    stage_values={"init": 0.3, "mid": 1.2, "end": 0.45},
    stage_lengths={"init": 30, "dev": 40, "mid": 50, "end": 30},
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
    """Compute wind speed and minimum relative humidity for Kc adjustment for maize."""
    compute_windspd_hursmin_mean(maize_kc_params, resolution=resolution, overwrite=overwrite)


if __name__ == "__main__":
    compute()
