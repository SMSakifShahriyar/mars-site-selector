
import tkinter as tk
from PIL import Image, ImageTk
import numpy as np
import cv2 as cv
import matplotlib.pyplot as plt


IMG_GRAY  = cv.imread('mola_1024x501.png', cv.IMREAD_GRAYSCALE)
IMG_COLOR = cv.imread('mola_color_1024x506.png')
RECT_WIDTH_KM = 670          # E–W size of rectangle in km
RECT_HT_KM    = 335          # N–S size of rectangle in km
MAX_ELEV_LIMIT = 55        
NUM_CANDIDATES = 20          
MARS_CIRCUM    = 21344      

if IMG_GRAY is None:
    raise FileNotFoundError("mola_1024x501.png not found (grayscale DEM).")
if IMG_COLOR is None:
    raise FileNotFoundError("mola_color_1024x506.png not found (color map).")


IMG_HT, IMG_WIDTH = IMG_GRAY.shape
PIXELS_PER_KM = IMG_WIDTH / MARS_CIRCUM
RECT_WIDTH = int(PIXELS_PER_KM * RECT_WIDTH_KM)
RECT_HT    = int(PIXELS_PER_KM * RECT_HT_KM)


LAT_30_N = int(IMG_HT / 3)
LAT_30_S = LAT_30_N * 2


STEP_X = int(RECT_WIDTH / 2)
STEP_Y = int(RECT_HT / 2)


screen = tk.Tk()
canvas = tk.Canvas(screen, width=IMG_WIDTH, height=IMG_HT + 130)


def lat_to_row(lat_deg: float) -> int:
    """
    Convert planetocentric latitude (deg, +N / -S) to image row for an
    equirectangular (cylindrical) map where row 0 = 90N, row = IMG_HT-1 = 90S.
    """
    # Clamp to range
    lat = max(-90.0, min(90.0, float(lat_deg)))
    row = int(round((90.0 - lat) / 180.0 * (IMG_HT - 1)))
    return max(0, min(IMG_HT - 1, row))


class Search():
    """Read image and identify landing rectangles based on input criteria."""
    def __init__(self, name):
        self.name = name
        # Per-rectangle records
        self.rect_coords = {}   # rect_id -> [ul_x, ul_y, lr_x, lr_y]
        self.rect_means  = {}   # rect_id -> mean gray
        self.rect_ptps   = {}   # rect_id -> peak-to-peak (np.ptp)
        self.rect_stds   = {}   # rect_id -> std dev (np.std)
        # Filtered lists
        self.ptp_filtered = []  # top-N lowest ptp
        self.std_filtered = []  # top-N lowest std
        self.high_graded_rects = []  # intersection of the two lists

    def run_rect_stats(self):
        ul_x, ul_y = 0, LAT_30_N
        lr_x, lr_y = RECT_WIDTH, LAT_30_N + RECT_HT
        rect_num = 1
        while True:
            # Grab subarray for current rectangle
            rect_img = IMG_GRAY[ul_y:lr_y, ul_x:lr_x]
            self.rect_coords[rect_num] = [ul_x, ul_y, lr_x, lr_y]

            # Use only low-lying rectangles (<= elevation limit)
            if np.mean(rect_img) <= MAX_ELEV_LIMIT:
                self.rect_means[rect_num] = float(np.mean(rect_img))
                self.rect_ptps[rect_num]  = float(np.ptp(rect_img))
                self.rect_stds[rect_num]  = float(np.std(rect_img))

            # Advance eastward
            rect_num += 1
            ul_x += STEP_X
            lr_x = ul_x + RECT_WIDTH

            # Wrap to next row when hitting right edge
            if lr_x > IMG_WIDTH:
                ul_x = 0
                ul_y += STEP_Y
                lr_x = RECT_WIDTH
                lr_y += STEP_Y

            
            if lr_y > LAT_30_S + STEP_Y:
                break

    def draw_qc_rects(self):
        """Draw all rectangle frames as a QC check (blue lines)."""
        img_copy = IMG_GRAY.copy()
        rects_sorted = sorted(self.rect_coords.items(), key=lambda x: x[0])

        print("\nRect Number and Corner Coordinates (ul_x, ul_y, lr_x, lr_y):")
        for k, v in rects_sorted:
            print(f"rect: {k}, coords: {v}")
            cv.rectangle(
                img_copy,
                (self.rect_coords[k][0], self.rect_coords[k][1]),
                (self.rect_coords[k][2], self.rect_coords[k][3]),
                (255, 0, 0), 1
            )
        cv.imshow(f'QC Rects {self.name}', img_copy)
        cv.waitKey(3000)
        cv.destroyAllWindows()

    def sort_stats(self):
        """Sort dictionaries by values and create lists of top N keys."""
        ptp_sorted = sorted(self.rect_ptps.items(), key=lambda x: x[1])
        self.ptp_filtered = [x[0] for x in ptp_sorted[:NUM_CANDIDATES]]

        std_sorted = sorted(self.rect_stds.items(), key=lambda x: x[1])
        self.std_filtered = [x[0] for x in std_sorted[:NUM_CANDIDATES]]

        
        for rect in self.std_filtered:
            if rect in self.ptp_filtered:
                self.high_graded_rects.append(rect)

    def draw_filtered_rects(self, image, filtered_rect_list):
        """Draw rectangles in list on given image and return annotated image."""
        img_copy = image.copy()
        for k in filtered_rect_list:
            cv.rectangle(
                img_copy,
                (self.rect_coords[k][0], self.rect_coords[k][1]),
                (self.rect_coords[k][2], self.rect_coords[k][3]),
                (255, 0, 0), 1
            )
            cv.putText(
                img_copy, str(k),
                (self.rect_coords[k][0] + 1, self.rect_coords[k][3] - 1),
                cv.FONT_HERSHEY_PLAIN, 0.65, (255, 0, 0), 1
            )

        
        cv.putText(img_copy, '30 N', (10, LAT_30_N - 7), cv.FONT_HERSHEY_PLAIN, 1, 255)
        cv.line(img_copy, (0, LAT_30_N), (IMG_WIDTH, LAT_30_N), (255, 0, 0), 1)
        cv.line(img_copy, (0, LAT_30_S), (IMG_WIDTH, LAT_30_S), (255, 0, 0), 1)
        cv.putText(img_copy, '30 S', (10, LAT_30_S + 16), cv.FONT_HERSHEY_PLAIN, 1, 255)
        return img_copy

    def make_final_display(self):
        """Use Tk to show color map with final rects & a text table of stats."""
        screen.title(f'Sites by MOLA Gray STD & PTP {self.name} Rect')

 
        img_color_rects = self.draw_filtered_rects(IMG_COLOR, self.high_graded_rects)

        
        img_converted = cv.cvtColor(img_color_rects, cv.COLOR_BGR2RGB)
        img_converted = ImageTk.PhotoImage(Image.fromarray(img_converted))
        canvas.create_image(0, 0, image=img_converted, anchor=tk.NW)

  
        txt_x = 5
        txt_y = IMG_HT + 20
        for k in self.high_graded_rects:
            canvas.create_text(
                txt_x, txt_y, anchor='w',
                text="rect={} mean elev={:.1f} std={:.2f} ptp={}"
                     .format(k, self.rect_means[k], self.rect_stds[k], self.rect_ptps[k])
            )
            txt_y += 15
            if txt_y >= int(canvas.cget('height')) - 10:
                txt_x += 300
                txt_y = IMG_HT + 20

        canvas.pack()

        canvas.image_ref = img_converted
        screen.mainloop()


def plot_elevation_profile(lat_deg: float):
    """
    Plot West–East elevation (grayscale) along a constant-latitude line.
    lat_deg: +N / -S degrees
    """
    row = lat_to_row(lat_deg)
    profile = IMG_GRAY[row, :].astype(np.float32)

    x = np.linspace(-180, 180, IMG_WIDTH)  # pretend x-axis is longitude in deg
    plt.figure(figsize=(10, 4))
    plt.plot(x, profile, lw=1)
    plt.title(f"Mars MOLA grayscale profile at {lat_deg:.2f}° latitude (row {row})")
    plt.xlabel("Longitude (°)")
    plt.ylabel("Relative elevation (gray value)")
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.show()

def plot_3d_surface(downsample: int = 2):
    """
    Render a quick 3D surface (downsample to keep it fast).
    """
    Z = IMG_GRAY[::downsample, ::downsample].astype(np.float32)
    ny, nx = Z.shape
    X, Y = np.meshgrid(np.arange(nx), np.arange(ny))

    fig = plt.figure(figsize=(9, 6))
    ax = fig.add_subplot(111, projection='3d')
    ax.plot_surface(X, Y, Z, rstride=1, cstride=1, linewidth=0,
                    antialiased=False, cmap='viridis')
    ax.set_title(f"Mars MOLA 3D surface (downsample={downsample}x)")
    ax.set_xlabel("X (pixels)")
    ax.set_ylabel("Y (pixels)")
    ax.set_zlabel("Relative elevation")
    # A bit of a nice view angle
    ax.view_init(elev=45, azim=-60)
    plt.tight_layout()
    plt.show()


def run_landing_selector():
    app = Search('670x335 km')
    app.run_rect_stats()
    app.draw_qc_rects()
    app.sort_stats()


    ptp_img = app.draw_filtered_rects(IMG_GRAY, app.ptp_filtered)
    cv.imshow(f'Sorted by ptp for {app.name}', ptp_img)
    cv.waitKey(3000)

    std_img = app.draw_filtered_rects(IMG_GRAY, app.std_filtered)
    cv.imshow(f'Sorted by std for {app.name}', std_img)
    cv.waitKey(3000)


    app.make_final_display()

def main():
    print("\nMars tools:")
    print(" 1 - Landing-site selector (original)")
    print(" 2 - Elevation profile across Olympus Mons (~18.5°N)")
    print(" 3 - Elevation profile (choose latitude)")
    print(" 4 - 3D surface plot")
    choice = input("Choose [1/2/3/4]: ").strip()

    if choice == "1" or choice == "":
        run_landing_selector()
    elif choice == "2":
        plot_elevation_profile(18.5)
    elif choice == "3":
        try:
            lat = float(input("Latitude in degrees (+N / -S, e.g., 0, 18.5, -12): ").strip())
        except Exception:
            lat = 0.0
        plot_elevation_profile(lat)
    elif choice == "4":
        plot_3d_surface(downsample=2)
    else:
        print("Unknown choice. Exiting.")

if __name__ == '__main__':
    main()
