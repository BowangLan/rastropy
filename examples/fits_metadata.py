"""Extract the fields of a FITS header, then edit a copy. No files required."""

from astropy.io import fits


def main():
    cards = [
        fits.Card.fromstring(line.ljust(80))
        for line in (
            "OBJECT  = 'Kepler-69   ' / target",
            "TELESCOP= 'Kepler'",
            "EXPTIME = 1.7655D+03 / seconds",
            "QUALITY =                    T",
            "FILTER  = 'clear'",
            "VISIT   =                   14",
            "VISIT   =                   15",
            "VISIT   =                   16",
            "VISIT   =                   17",
        )
    ]
    fields = list(map(tuple, cards))
    header = fits.Header(cards)
    copy = header.copy()
    copy["VISIT", 1] = 42
    assert header["VISIT", 1] == 15
    assert copy["VISIT", 1] == 42
    print(fields)
    print("Original", header["VISIT", 1], "Edited", copy["VISIT", 1])


if __name__ == "__main__":
    main()
