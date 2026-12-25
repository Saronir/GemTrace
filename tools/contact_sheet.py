#!/usr/bin/env python3
"""Arrange actual GemTrace example renders into a labelled comparison figure.

Optional dependency: matplotlib. Run render_examples.py first.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from render_examples import SCENES

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,default=Path("renders/gallery"))
    parser.add_argument("--output",type=Path,default=Path("renders/GemTrace-gallery.png"))
    args=parser.parse_args()
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg
    fig,axes=plt.subplots(2,3,figsize=(12,9.7),dpi=160,facecolor="#242424")
    fig.subplots_adjust(left=.025,right=.975,top=.865,bottom=.08,wspace=.04,hspace=.23)
    fig.text(.035,.956,"GemTrace",fontsize=29,fontweight="bold",color="#f3ede3",ha="left")
    meta=None
    versions=set()
    for ax,(stem,title,cut,material) in zip(axes.flat,SCENES):
        path=args.input/(stem+".png")
        if not path.is_file():
            raise SystemExit(f"Missing {path}; run tools/render_examples.py first.")
        meta=json.loads(path.with_suffix(".json").read_text())
        versions.add(meta.get("version","unknown"))
        ax.imshow(mpimg.imread(path));ax.set_axis_off()
        ax.set_title(title,fontsize=12,color="#f3ede3",pad=10,fontweight="medium")
        geom=meta["geometry"]
        ax.text(.5,-.05,f'{geom["width_mm"]:.2f} × {geom["length_mm"]:.2f} mm  ·  {geom["facets"]} facets',
                transform=ax.transAxes,ha="center",va="top",fontsize=8,color="#b9b6af")
    version_label=" / ".join(sorted(versions))
    fig.text(.037,.916,f"SPECTRAL GEMSTONE STUDIES  /  {version_label}",fontsize=10,color="#afcfc9",ha="left")
    spec=meta["render"]
    fig.text(.035,.034,f'380–780 nm  ·  {spec["spp"]:,} wavelength paths/pixel  ·  studio illumination  ·  identical camera settings',
             fontsize=8.5,color="#d2cdc4",ha="left")
    fig.text(.035,.015,"Idealized geometry. Coloured presets use illustrative absorption spectra. Facet counts include the girdle and culet.",
             fontsize=7.8,color="#a7a7a2",ha="left")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(args.output,dpi=160,facecolor=fig.get_facecolor())
    plt.close(fig)
    print(f"Saved {args.output}")

if __name__=="__main__":
    main()
