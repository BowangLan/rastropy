"""Narrow stored-field scientific projection; no model/lazy-FITS getters.

Unknown required scientific types fail. Raw volatile metadata is retained outside
selected AA equality; this is not a complete object graph or purity proof.
"""

import datetime
import enum
import hashlib
import os
import struct
import tempfile
from pathlib import Path


def klass(v):
    return type(v).__module__ + "." + type(v).__qualname__


def stored(v):
    return object.__getattribute__(v, "__dict__")


class Capture:
    def __init__(self, out, np, u, Table, Time, SkyCoord, BaseModel):
        self.out = Path(out)
        self.np = np
        self.u = u
        self.Table = Table
        self.Time = Time
        self.SkyCoord = SkyCoord
        self.BaseModel = BaseModel
        (self.out / "arrays").mkdir()
        self.objects = {}
        self.rawobjects = {}
        self.in_raw = False

    def array(self, v, path):
        np = self.np
        a = np.asarray(v)
        assert not a.dtype.hasobject, "object dtype unsupported"
        assert a.nbytes <= 128 * 2**20, "capture size guard; no truncation"
        if not self.in_raw:
            self.objects[path] = v
        with tempfile.NamedTemporaryFile(
            dir=self.out / "arrays", prefix="partial-", suffix=".npy", delete=False
        ) as f:
            tmp = Path(f.name)
            np.save(f, a, allow_pickle=False)
        h = hashlib.sha256()
        with tmp.open("rb") as f:
            while data := f.read(65536):
                h.update(data)
        name = h.hexdigest() + ".npy"
        target = self.out / "arrays" / name
        if target.exists():
            assert target.stat().st_size == tmp.stat().st_size
            tmp.unlink()
        else:
            os.rename(tmp, target)
        flags = getattr(v, "flags", a.flags)
        return dict(
            class_name=klass(v),
            dtype=a.dtype.str,
            dtype_descr=a.dtype.descr,
            shape=list(a.shape),
            strides=list(getattr(v, "strides", a.strides)),
            flags={
                n: bool(flags[n])
                for n in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
            },
            base_class=klass(getattr(v, "base", None)),
            unit=str(v.unit) if isinstance(v, self.u.Quantity) else None,
            NPY=dict(file=name, bytes=target.stat().st_size, sha256=h.hexdigest()),
        )

    def raw_atom(self, v, path):
        before = self.in_raw
        self.in_raw = True
        try:
            return self.atom(v, path)
        finally:
            self.in_raw = before

    def atom(self, v, path="raw", depth=0):
        assert depth < 20, "metadata depth unsupported"
        if v is None or type(v) in (str, int, bool):
            return v
        if type(v) is float:
            return dict(float64_bits_le=struct.pack("<d", v).hex())
        if isinstance(v, self.np.ndarray) or isinstance(v, self.np.generic):
            return self.array(v, path)
        if isinstance(v, self.u.UnitBase):
            return dict(class_name=klass(v), unit=str(v))
        if isinstance(v, (datetime.datetime, datetime.date)):
            return dict(class_name=klass(v), ISO=v.isoformat(), fold=getattr(v, "fold", None))
        if isinstance(v, enum.Enum):
            return dict(class_name=klass(v), value=self.atom(v.value, path, depth + 1))
        if isinstance(v, Path):
            return dict(class_name=klass(v), path=str(v))
        if isinstance(v, (list, tuple)):
            return [self.atom(x, path + f"[{i}]", depth + 1) for i, x in enumerate(v)]
        if isinstance(v, dict):
            assert all(isinstance(k, str) for k in v)
            return [[k, self.atom(x, path + "." + k, depth + 1)] for k, x in v.items()]
        if klass(v) in ("gammapy.maps.region.ndmap.RegionNDMap", "gammapy.maps.wcs.ndmap.WcsNDMap"):
            return self.map(v, path)
        if isinstance(v, self.Time):
            return dict(
                class_name=klass(v),
                format=v.format,
                scale=v.scale,
                jd1=self.array(v.jd1, path + ".jd1"),
                jd2=self.array(v.jd2, path + ".jd2"),
            )
        if isinstance(v, self.SkyCoord):
            frame = stored(v)["_sky_coord_frame"]
            data = stored(frame)["_data"]
            assert any(isinstance(x, self.u.Quantity) for x in stored(data).values()), (
                "unknown stored coordinate representation"
            )
            return dict(
                class_name=klass(v),
                frame_class=klass(frame),
                stored_representation_class=klass(data),
                stored_components={
                    k: self.atom(x, path + "." + k, depth + 1)
                    for k, x in stored(data).items()
                    if isinstance(x, self.u.Quantity)
                },
                hidden_frame_cache_and_attributes_not_certified=True,
            )
        if isinstance(v, self.Table):
            return self.table(v, path)
        if isinstance(v, self.BaseModel) and type(v).__module__.startswith("gammapy."):
            return dict(class_name=klass(v), stored_fields=self.atom(stored(v), path, depth + 1))
        raise TypeError(
            "unsupported selected/raw scientific metadata type " + klass(v) + " at " + path
        )

    def axis(self, v, path):
        assert klass(v) in ("gammapy.maps.axes.MapAxis", "gammapy.maps.axes.LabelMapAxis")
        d = stored(v)
        keys = (
            "_name",
            "_nodes",
            "_labels",
            "_node_type",
            "_interp",
            "_boundary_type",
            "_nbin",
            "_pix_offset",
            "_unit",
        )
        return dict(
            class_name=klass(v), fields={k: self.atom(d[k], path + "." + k) for k in keys if k in d}
        )

    def map(self, v, path):
        if v is None:
            return None
        assert klass(v) in (
            "gammapy.maps.region.ndmap.RegionNDMap",
            "gammapy.maps.wcs.ndmap.WcsNDMap",
        ), klass(v)
        d = stored(v)
        if not self.in_raw:
            self.objects[path] = v
        assert not isinstance(d["_data"], self.np.ma.MaskedArray), "masked map data unsupported"
        g = d["_geom"]
        gd = stored(g)
        if "_meta" in d:
            self.rawobjects[path + ".metadata"] = self.raw_atom(d["_meta"], path + ".metadata")
        assert klass(g) in ("gammapy.maps.region.geom.RegionGeom", "gammapy.maps.wcs.geom.WcsGeom")
        axes = stored(gd["_axes"])["_axes"]
        return dict(
            class_name=klass(v),
            data=self.array(d["_data"], path + "._data"),
            unit=str(d["_unit"]),
            geometry=dict(
                class_name=klass(g),
                axes=[self.axis(x, path + f".axis{i}") for i, x in enumerate(axes)],
                full_WCS_region_and_cache_equivalence_not_certified=True,
            ),
        )

    def covariance(self, v, path):
        if v is None:
            return None
        assert klass(v) == "gammapy.modeling.covariance.Covariance"
        d = stored(v)
        return dict(
            class_name=klass(v),
            stored_data=self.atom(d.get("_data"), path + "._data"),
            stored_variance=self.atom(d.get("_variance"), path + "._variance"),
        )

    def model(self, v, path):
        if v is None:
            return None
        if not self.in_raw:
            self.objects[path] = v
        d = stored(v)
        name = klass(v)
        if "_name" in d:
            self.rawobjects[path + ".name"] = d["_name"]
        if name in (
            "gammapy.modeling.models.core.Models",
            "gammapy.modeling.models.core.DatasetModels",
        ):
            return dict(
                class_name=name,
                models=[self.model(x, path + f".model{i}") for i, x in enumerate(d["_models"])],
                covariance=self.covariance(d.get("_covariance"), path + ".covariance"),
            )
        if name == "gammapy.modeling.models.cube.SkyModel":
            assert d.get("_spatial_model") is None and d.get("_temporal_model") is None
            return dict(
                class_name=name,
                spectral=self.model(d["_spectral_model"], path + ".spectral"),
                covariance=self.covariance(d.get("_covariance"), path + ".covariance"),
                apply_irf=self.atom(d.get("apply_irf"), path + ".apply_irf"),
            )
        assert name in (
            "gammapy.modeling.models.spectral.ExpCutoffPowerLawSpectralModel",
            "gammapy.modeling.models.spectral.PowerLawSpectralModel",
            "gammapy.modeling.models.spectral.PowerLawNormSpectralModel",
        ), name
        parameters = {}
        for key, value in d.items():
            if klass(value) == "gammapy.modeling.parameter.Parameter":
                self.objects[path + "." + key] = value
                pd = stored(value)
                assert pd.get("_prior") is None
                self.rawobjects[path + "." + key + ".link_label_io"] = self.atom(
                    pd.get("_link_label_io"), path + "." + key + ".link_label_io"
                )
                parameters[key] = {
                    k: self.atom(pd[k], path + "." + key + "." + k)
                    for k in (
                        "_name",
                        "_value",
                        "_factor",
                        "_scale",
                        "_unit",
                        "_min",
                        "_max",
                        "_frozen",
                        "frozen",
                        "_error",
                        "_type",
                        "_scan_min",
                        "_scan_max",
                        "_scan_n_values",
                        "_scan_n_sigma",
                        "_scan_values",
                        "_scale_method",
                        "_scale_transform",
                        "interp",
                    )
                    if k in pd
                }
        assert parameters, "spectral model has no captured Parameter fields"
        return dict(
            class_name=name,
            parameters=parameters,
            covariance=self.covariance(d.get("_covariance"), path + ".covariance"),
        )

    def flux(self, v, path):
        assert klass(v) == "gammapy.estimators.points.core.FluxPoints"
        d = stored(v)
        maps = d["_data"]
        if klass(maps) == "gammapy.maps.maps.Maps":
            maps = stored(maps)["_data"]
        assert type(maps) is dict
        return dict(
            class_name=klass(v),
            all_stored_flux_maps={k: self.map(x, path + "." + k) for k, x in maps.items()},
            reference_model=self.model(d["_reference_model"], path + ".reference_model"),
            filter_success_nan=self.atom(d["_filter_success_nan"], path + ".filter_success_nan"),
        )

    def dataset(self, v, path, final):
        name = klass(v)
        d = stored(v)
        if not self.in_raw:
            self.objects[path] = v
        for key in ("_name", "_meta", "meta_table"):
            if key in d:
                self.rawobjects[path + "." + key] = self.raw_atom(d[key], path + "." + key)
        if name == "gammapy.datasets.core.Datasets":
            datasets = d["_datasets"]
            names = [stored(x)["_name"] for x in datasets]
            assert not names or names == ["23523", "23526", "23559", "23592"]
            return dict(
                class_name=name,
                explicit_observation_names=names,
                datasets=[self.dataset(x, path + f"[{i}]", final) for i, x in enumerate(datasets)],
            )
        if name == "gammapy.datasets.flux_points.FluxPointsDataset":
            return dict(
                class_name=name,
                data=self.flux(d["data"], path + ".data"),
                models=self.model(d.get("_models"), path + ".models"),
                stat_type=d["_stat_type"],
                stored_mask_safe=self.atom(d.get("_mask_safe"), path + "._mask_safe"),
                stored_mask_fit=self.atom(d.get("mask_fit"), path + ".mask_fit"),
                stored_mask_valid=self.atom(d.get("_mask_valid"), path + "._mask_valid"),
                stat_kwargs=self.atom(d["stat_kwargs"], path + ".stat_kwargs"),
            )
        assert name in (
            "gammapy.datasets.spectrum.SpectrumDataset",
            "gammapy.datasets.spectrum.SpectrumDatasetOnOff",
        ), name
        maps = {}
        for key in (
            "counts",
            "counts_off",
            "exposure",
            "acceptance",
            "acceptance_off",
            "mask_safe",
            "mask_fit",
        ):
            if key in d:
                maps[key] = dict(realized=True, map=self.map(d[key], path + "." + key))
            elif "_" + key + "_hdu" in d:
                assert not final, "required final selected map remains lazy: " + path + "." + key
                assert klass(d["_" + key + "_hdu"]) == "gammapy.utils.fits.HDULocation"
                maps[key] = dict(
                    realized=False, known_lazy_location=True, numeric_value_not_observed=True
                )
        required = ("counts", "exposure", "mask_safe", "mask_fit") + (
            ("counts_off", "acceptance", "acceptance_off")
            if name.endswith("SpectrumDatasetOnOff")
            else ()
        )
        assert set(required) <= set(maps), "missing declared map field at " + path
        assert "edisp" in d or "_edisp_hdu" in d, "missing edisp disposition"
        edisp = None
        if "edisp" in d and d["edisp"] is not None:
            e = d["edisp"]
            assert klass(e) == "gammapy.irf.edisp.map.EDispKernelMap"
            ed = stored(e)
            edisp = dict(
                class_name=klass(e),
                map=self.map(ed["_irf_map"], path + ".edisp"),
                exposure=self.map(ed.get("exposure_map"), path + ".edisp.exposure"),
            )
        elif "_edisp_hdu" in d:
            assert not final, "required final edisp remains lazy"
        return dict(
            class_name=name,
            stored_maps=maps,
            edisp=edisp,
            models=self.model(d.get("_models"), path + ".models"),
            stat_type=d.get("_stat_type"),
            generated_name_and_metadata_in_raw_provenance_only=True,
        )

    def table(self, v, path):
        assert isinstance(v, self.Table)
        columns = {}
        for name in v.colnames:
            c = v.columns[name]
            if isinstance(c, self.Time):
                columns[name] = self.atom(c, path + "." + name)
                continue
            value = dict(
                class_name=klass(c),
                values=self.array(c, path + "." + name),
                unit=str(c.unit) if getattr(c, "unit", None) is not None else None,
            )
            if hasattr(c, "mask"):
                value["mask"] = self.array(c.mask, path + "." + name + ".mask")
            columns[name] = value
        return dict(class_name=klass(v), colnames=list(v.colnames), columns=columns)

    def fit(self, v, path):
        assert klass(v) == "gammapy.modeling.fit.FitResult"
        d = stored(v)
        o = d["_optimize_result"]
        c = d["_covariance_result"]
        od = stored(o)
        assert klass(o) == "gammapy.modeling.fit.OptimizeResult" and (
            c is None or klass(c) == "gammapy.modeling.fit.CovarianceResult"
        )
        return dict(
            class_name=klass(v),
            optimize={
                k: self.atom(od[k], path + "." + k)
                for k in ("_success", "_message", "_backend", "_method", "_nfev", "_total_stat")
            },
            models=self.model(od["_models"], path + ".models"),
            covariance=None
            if c is None
            else {
                k: self.atom(value, path + ".covariance." + k)
                for k, value in stored(c).items()
                if k in ("_success", "_message", "_backend", "_method", "_matrix")
            },
        )

    def snapshot(self, namespace, index, selected_names, final=False):
        self.objects = {}
        self.rawobjects = {}
        self.in_raw = False
        selected = {}
        raw = {}
        for name in selected_names:
            assert name in namespace, "missing selected root " + name
            v = namespace[name]
            path = name
            if name in ("result_joint", "result_stacked"):
                selected[name] = self.fit(v, path)
            elif name in ("flux_points", "flux_points_no_ul"):
                selected[name] = self.flux(v, path)
            elif name.startswith("model") or name == "spectral_model":
                selected[name] = self.model(v, path)
                if name == "model":
                    assert stored(v)["_name"] == "crab"
            elif name in (
                "datasets",
                "dataset_empty",
                "dataset_stacked",
                "flux_points_dataset",
                "flux_points_dataset_no_ul",
            ):
                selected[name] = self.dataset(v, path, final)
            elif name == "info_table":
                selected[name] = self.table(v, path)
            elif name in ("energy_axis", "energy_axis_true"):
                selected[name] = self.axis(v, path)
            elif name == "energy_edges":
                selected[name] = self.array(v, path)
            elif name == "exclusion_mask":
                selected[name] = self.map(v, path)
            else:
                raise TypeError("undeclared selected root " + name)
            d = stored(v) if hasattr(v, "__dict__") else {}
            raw[name] = {
                k: self.raw_atom(d[k], path + ".raw." + k)
                for k in ("_name", "meta", "_meta", "meta_table")
                if k in d
            }
            if name == "datasets":
                raw[name]["dataset_volatile_metadata"] = [
                    {
                        k: self.raw_atom(stored(x)[k], path + f".raw.dataset{i}." + k)
                        for k in ("_name", "_meta", "meta_table")
                        if k in stored(x)
                    }
                    for i, x in enumerate(d["_datasets"])
                ]
        aliases = {
            path: [other for other, obj in self.objects.items() if obj is v]
            for path, v in self.objects.items()
        }
        return dict(
            index=index,
            selected=selected,
            selected_object_identity_aliases=aliases,
            raw_excluded_name_metadata_provenance=raw,
            raw_nested_volatile_provenance=self.rawobjects,
            full_hidden_state_alias_WCS_graph_or_observer_purity_proved=False,
        )
