See web_map.py

## Overview
Currently images are fetched based on centerpoint lon,lat and a given radius
What's the idea? currently fetching of images happens over large area, with the grid i have more control and can logically split data collection into even smaller chunks

Knowing given lon, lat and radius I want to create a split geographical grid

there will be top left quadrant, top right, bottom left, bottom right
Each quadrant is 4x4 and evenly divides the provided input radius

## Example diagram:

TL11,TL12,TL13,TL14 TR11,TR12,TR13,TR14
TL21,TL22,TL23,TL24 TR21,TR22,TR23,TR24
TL31,TL32,TL33,TL34 TR31,TR32,TR33,TR34
TL41,TL42,TL43,TL44 TR41,TR42,TR43,TR44
                (center)
BL11,BL12,BL13,BL14 BR11,BR12,BR13,BR14 
BL21,BL22,BL23,BL24 BR21,BR22,BR23,BR24
BL31,BL32,BL33,BL34 BR31,BR32,BR33,BR34
BL41,BL42,BL43,BL44 BR41,BR42,BR43,BR44

Each element is a separate object named GeoCell:

## Example of TL11 GeoCell:
attributes:
    key: TL11
    bounding_box (i will use that later to fetch images in geographically chunked manner from mapillary)
    center_geo: lon, lat of center
    height_meters
    width_meters


## GeoGrid 

GeoGrid object is used to initialize GeoCells, example:

gg = GeoGrid(lon=1.23, lat.3.45, radius=1000)  (this creates geocells)
    for cell in gg:
        print(cell.key)

GeoGrid contains the following:
    attributes:
        bounding_box
        height_meters
        width_meters
        geocells

## Quality control

All the classes for this implementation are to be added inside "data" folder to split the code and minimize clutter

Make sure to write clean human readable OOP code for this implementation