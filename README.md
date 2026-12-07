# WoodSense

### A Digital Image Analysis Tool for Qualitative Cadmium Detection Using Engineered Bacteria-Loaded Transparent Wood

## 1. Overview

WoodSense is a Python-based image analysis program developed for the qualitative screening of cadmium ions (Cd²⁺) using engineered bacteria-loaded transparent wood.

The program compares the color difference between an uninduced reference wood sample (0 μM Cd²⁺) and an unknown test sample through digital image processing.

By integrating OpenCV, NumPy, and the CIEDE2000 (ΔE00) color difference algorithm, WoodSense enables automated color analysis and qualitative classification of cadmium-responsive wood samples.

## 2. Key Features

- Image import and visualization
- Manual selection of regions of interest (ROIs)
- Color feature extraction
- Color conversion to the CIE L*a*b* color space
- CIEDE2000 (ΔE00) color difference calculation
- Threshold-based qualitative classification
- Automatic detection result display
- Analysis result visualization

## 3. Detection Principle

An uninduced wood sample (0 μM Cd²⁺) is used as the reference control.

The color difference between the reference and test samples is calculated using the CIEDE2000 (ΔE00) algorithm.

A preliminary decision threshold of 19.6 is used for qualitative screening:

- ΔE00 ≥ 19.6: CADMIUM DETECTED
- ΔE00 < 19.6: CADMIUM NOT DETECTED

This threshold represents an image-based color difference criterion and does not directly correspond to a specific Cd²⁺ concentration.

## 4. Installation Requirements

- Python 3
- OpenCV
- NumPy
- Pillow
- Tkinter (included in most standard Python installations)

Install the required Python packages using:

```bash
pip install -r requirements.txt
```

## 5. Usage

Run the program:

```bash
python wood_cadmium_detector.py
```

The general workflow is as follows:

1. Import a photograph containing the uninduced 0 μM control sample and the unknown test sample.
2. Select the region of interest (ROI) corresponding to the reference control.
3. Select the ROI corresponding to the unknown sample.
4. Perform color difference analysis using the CIEDE2000 algorithm.
5. View the calculated ΔE00 value and qualitative detection result.

## 6. Image Acquisition Conditions

The image acquisition conditions used in this study were:

- Smartphone: OPPO Reno11 Pro
- Illumination: White LED light
- Light source position: Directly above the samples
- Light-to-sample distance: 40 cm

The reference and test samples were photographed side by side under identical imaging conditions to minimize variations associated with image acquisition.

## 7. Limitations

WoodSense is designed for qualitative screening based on color differences.

It does not directly quantify Cd²⁺ concentrations. The classification result depends on image acquisition conditions, sample preparation, ROI selection, and the predefined ΔE00 decision threshold.

The threshold should be validated for the intended experimental conditions before practical application.

## 8. Source Code

The source code is publicly available at:

https://github.com/rinnki-123/WoodSense

## 9. License

No open-source license has been assigned at this stage.
