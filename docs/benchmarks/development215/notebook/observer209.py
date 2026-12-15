"""Selected scientific namespace observations; unchanged202 numeric BlobStore."""

from base_snapshot import Snapshot as BaseSnapshot
from base_snapshot import name

NAMES = (
    "search_result",
    "lc_collection",
    "lc",
    "period",
    "bls",
    "planet_b_period",
    "planet_b_t0",
    "planet_b_dur",
    "planet_b_mask",
    "masked_lc",
    "planet_b_model",
    "planet_c_period",
    "planet_c_t0",
    "planet_c_dur",
    "planet_c_model",
)


class Snapshot(BaseSnapshot):
    def __init__(self, store):
        super().__init__(store)
        from astropy.time import TimeDelta

        self.TimeDelta = TimeDelta
        self.Time = (self.Time, TimeDelta)

    def table(self, value):
        result = super().table(value)
        # One namespace owns one array_ref table. Avoid repeating the complete
        # shared table inside each of the17 collection members and BLS fields.
        del result["arrays"]
        return result

    def array(self, original, label):
        array = self.np.asarray(original)
        if not array.dtype.hasobject:
            return super().array(original, label)
        # Search table mission/# are object columns. Preserve each typed
        # referent; pointer slot bytes are process addresses, not numeric data.
        assert array.dtype.fields is None
        row = dict(
            label=label,
            source_class=name(original),
            dtype=array.dtype.str,
            shape=list(array.shape),
            strides=list(array.strides),
            flags={
                k: bool(array.flags[k])
                for k in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
            },
            base_class=None if array.base is None else name(array.base),
            object_pointer_bytes_not_comparable=True,
            typed_referents=[self.encode(v, label + ".object") for v in array.flat],
        )
        ident = len(self.rows)
        self.rows.append(row)
        return dict(array_ref=ident)

    def time(self, value, label):
        if not isinstance(value, self.TimeDelta):
            return super().time(value, label)
        return dict(
            type=name(value),
            format=value.format,
            scale=value.scale,
            precision=value.precision,
            in_subfmt=value.in_subfmt,
            out_subfmt=value.out_subfmt,
            shape=list(value.shape),
            ndim=value.ndim,
            writeable=value.writeable,
            location_attribute_absent=True,
            jd1=self.array(value.jd1, label + ".jd1"),
            jd2=self.array(value.jd2, label + ".jd2"),
            mask=self.array(value.mask, label + ".mask"),
        )

    def encode(self, value, label):
        import lightkurve as lk
        from astropy.table import Table
        from astropy.timeseries import BoxLeastSquares
        from lightkurve.periodogram import BoxLeastSquaresPeriodogram

        if isinstance(value, self.Time):
            return self.time(value, label)
        if isinstance(value, Table):
            return self.table(value)
        if isinstance(value, self.u.Quantity):
            data, mask = self.get_data_and_mask(value.value)
            return dict(
                type=name(value),
                unit=str(value.unit),
                data=self.array(data, label),
                mask=None if mask is None else self.array(mask, label + ".mask"),
            )
        if type(value) is lk.SearchResult:
            return dict(
                type=name(value),
                table=self.table(value.table),
                display_extra_columns=super().encode(
                    value.display_extra_columns, label + ".display_extra_columns"
                ),
            )
        if type(value) is lk.LightCurveCollection:
            return dict(type=name(value), items=[self.table(v) for v in value])
        if type(value) in (BoxLeastSquares, BoxLeastSquaresPeriodogram):
            return dict(
                type=name(value),
                stored_fields=[
                    [k, self.encode(v, label + "." + k)] for k, v in vars(value).items()
                ],
            )
        return super().encode(value, label)

    def namespace(self, namespace):
        values = {key: self.encode(namespace[key], key) for key in NAMES if key in namespace}
        names = list(values)
        return dict(
            values=values,
            arrays=self.rows,
            named_object_aliases=[
                [a, b]
                for i, a in enumerate(names)
                for b in names[:i]
                if namespace[a] is namespace[b]
            ],
            omitted_non_scientific_namespace_roots=sorted(
                key for key in namespace if not key.startswith("_") and key not in NAMES
            ),
            matplotlib_complete_live_object_graph_observed=False,
            object_pointer_bytes_observed=False,
        )
