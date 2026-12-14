"""Fixed fixtures and public/component boundaries. No module-level science imports."""

KEPLER_SHA = "b648bf31893ab3eca26260d6c3077ac0e650b712823ae1134381d356fdf64cba"
KEPLER_COLUMNS = [
    "time",
    "timecorr",
    "cadenceno",
    "sap_flux",
    "sap_flux_err",
    "sap_bkg",
    "sap_bkg_err",
    "pdcsap_flux",
    "pdcsap_flux_err",
    "sap_quality",
    "psf_centr1",
    "psf_centr1_err",
    "psf_centr2",
    "psf_centr2_err",
    "mom_centr1",
    "mom_centr1_err",
    "mom_centr2",
    "mom_centr2_err",
    "pos_corr1",
    "pos_corr2",
]
CASES = {
    "kepler14280_nanmedian_operator": {
        "kind": "observed_public_operator",
        "rows": 14280,
        "columns": 20,
        "operation": "nanmedian",
        "bin_seconds": 1200,
        "extra_live_estimate_bytes": 32 * 2**20,
    },
    "kepler14280_nanmedian_read_operator": {
        "kind": "observed_public_read_and_operator",
        "rows": 14280,
        "columns": 20,
        "operation": "nanmedian",
        "bin_seconds": 1200,
        "extra_live_estimate_bytes": 32 * 2**20,
    },
    "generated100k_nanmedian_public": {
        "kind": "generated_public_TimeSeries",
        "rows": 100000,
        "columns": 4,
        "operation": "nanmedian",
        "bin_seconds": 10,
        "extra_live_estimate_bytes": 64 * 2**20,
    },
    "generated1m_nanmedian_public": {
        "kind": "generated_public_TimeSeries",
        "rows": 1000000,
        "columns": 4,
        "operation": "nanmedian",
        "bin_seconds": 10,
        "extra_live_estimate_bytes": 160 * 2**20,
    },
    "super10m100k_nanmean_component": {
        "kind": "generated_private_reduceat_component_NOT_whole_public_workflow",
        "rows": 10000000,
        "groups": 100000,
        "operation": "nanmean",
        "extra_live_estimate_bytes": 96 * 2**20,
    },
    "super10m100k_nanmedian_component": {
        "kind": "generated_private_reduceat_component_NOT_whole_public_workflow",
        "rows": 10000000,
        "groups": 100000,
        "operation": "nanmedian",
        "extra_live_estimate_bytes": 96 * 2**20,
    },
    "generated100k_default_public": {
        "kind": "generated_public_TimeSeries",
        "rows": 100000,
        "columns": 4,
        "operation": None,
        "bin_seconds": 10,
        "extra_live_estimate_bytes": 64 * 2**20,
    },
    "generated1m_default_public": {
        "kind": "generated_public_TimeSeries",
        "rows": 1000000,
        "columns": 4,
        "operation": None,
        "bin_seconds": 10,
        "extra_live_estimate_bytes": 160 * 2**20,
    },
}


class Fixture:
    def __init__(self, case, kepler):
        import numpy as np
        from astropy import units as u
        from astropy.time import Time
        from astropy.timeseries import TimeSeries

        self.np, self.u, self.TimeSeries = np, u, TimeSeries
        self.case, self.spec, self.kepler = case, CASES[case], kepler
        self.table, self.values, self.starts = None, None, None
        self.bin_size = None
        n = self.spec["rows"]
        if self.spec["kind"].startswith("observed"):
            # Original official reader, all physical rows and all 20 columns.
            self.table = self.read()
            assert len(self.table) == 14280 and len(self.table.colnames) == 20
            assert [name.lower() for name in self.table.colnames] == KEPLER_COLUMNS
            self.bin_size = 20 * u.min
        elif self.spec["kind"] == "generated_public_TimeSeries":
            offsets = np.arange(n, dtype=np.float64)
            times = Time(2451545.0, offsets / 86400.0, format="jd", scale="tdb")
            flux = (1.0 + (offsets % 1009) / 1009.0).astype(np.float32)
            error = 0.01 + (offsets % 127) / 12700.0
            quality = (offsets % 16).astype(np.int32)
            # Isolated NaNs, never an all-NaN 10-second group. No warning filter.
            flux[::97], error[::193] = np.nan, np.nan
            self.table = TimeSeries(time=times)
            self.table["flux"] = flux * (u.electron / u.s)
            self.table["flux_err"] = error * (u.electron / u.s)
            self.table["quality"] = quality
            self.table.meta = {
                "fixture": "generated_not_observed",
                "seed": 20261209,
                "cadence_seconds": 1,
                "no_quality_filter": True,
            }
            assert self.table["flux"].dtype == np.dtype("f4")
            assert self.table["flux_err"].dtype == np.dtype("f8")
            assert self.table["quality"].dtype == np.dtype("i4")
            self.bin_size = 10 * u.s
        else:
            # Every input byte is deterministic, generated in bounded chunks.
            self.values = np.empty(n, dtype=np.float64)
            chunk_rows = 131072
            for start in range(0, n, chunk_rows):
                stop = min(start + chunk_rows, n)
                x = np.arange(start, stop, dtype=np.int64)
                block = (x % 2047).astype(np.float64) / 1024.0 - 0.75
                block[x % 31 == 0] = np.nan
                self.values[start:stop] = block
            # 100k unequal range groups. Each 100-group block has 10000 rows,
            # one4097-row group,98 lengths drawn from8..104, and one463-row
            # remainder. Repeated1000 times; every group has finite values.
            pattern = [4097] + [8 + ((k * 37) % 97) for k in range(99)]
            pattern[-1] += 10000 - sum(pattern)
            assert min(pattern) == 8 and max(pattern) == 4097 and sum(pattern) == 10000
            lengths = np.tile(np.array(pattern, dtype=np.intp), 1000)
            assert lengths.size == 100000 and int(lengths.sum()) == n
            self.starts = np.empty(100000, dtype=np.intp)
            self.starts[0] = 0
            np.cumsum(lengths[:-1], out=self.starts[1:])
            assert self.values.dtype == np.dtype("f8") and self.values.flags.c_contiguous
            assert self.starts.dtype == np.dtype(np.intp) and self.starts.flags.c_contiguous

    def read(self):
        return self.TimeSeries.read(self.kepler, format="kepler.fits", unit_parse_strict="silent")

    def call(self, aggregate, helper_module):
        operation = self.spec["operation"]
        reducer = None if operation is None else getattr(self.np, operation)
        if self.values is not None:
            # Resolve the SAME genuine helper binding dynamically in every role;
            # R's explicit scope owns this binding only during the call.
            return helper_module.reduceat(self.values, self.starts, reducer)
        table = (
            self.read() if self.spec["kind"] == "observed_public_read_and_operator" else self.table
        )
        return aggregate(table, time_bin_size=self.bin_size, aggregate_func=reducer)

    def capture_inputs(self, observer):
        if self.values is not None:
            values = observer.array(self.values, "values")
            starts = observer.array(self.starts, "starts")
            return {
                "kind": self.spec["kind"],
                "values": values,
                "starts": starts,
                "arrays": observer.rows,
            }
        return observer.table(self.table)

    def capture_output(self, output, observer):
        return (
            observer.component(output, "reduceat_output")
            if self.values is not None
            else observer.table(output)
        )
