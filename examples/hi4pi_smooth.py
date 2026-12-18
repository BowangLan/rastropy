"""Smooth the spatial planes of a reduced HI4PI FITS cube and write another FITS file."""

from astropy.convolution import Gaussian2DKernel
from spectral_cube import SpectralCube


def smooth(source, output, callback, channels=450):
    cube = SpectralCube.read(source)
    start = (cube.shape[0] - channels) // 2
    if not 1 <= channels <= cube.shape[0]:
        raise ValueError("channels must be within the source cube")
    selected = cube[start : start + channels]
    kernel = Gaussian2DKernel(2.0)
    result = selected.spatial_smooth(
        kernel, convolve=callback, use_memmap=False, parallel=False, num_cores=1
    )
    result.hdu.writeto(output)
    return result


if __name__ == "__main__":
    import argparse
    from contextlib import nullcontext

    from astropy.convolution import convolve_fft

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--channels", type=int, default=450)
    parser.add_argument("--reuse", action="store_true")
    args = parser.parse_args()
    if args.reuse:
        import rastropy

        context = rastropy.reuse_fft_kernels()
    else:
        context = nullcontext(convolve_fft)
    with context as callback:
        smooth(args.source, args.output, callback, args.channels)
