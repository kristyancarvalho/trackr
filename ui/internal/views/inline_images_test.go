package views

import "testing"

func TestFitSizeLimitsWidthAndHeight(t *testing.T) {
	cases := []struct {
		width, height, column, wantWidth, wantHeight int
	}{
		{1500, 1000, 700, 489, 326},
		{800, 1600, 700, 180, 360},
		{200, 100, 700, 200, 100},
		{0, 100, 700, 0, 0},
	}
	for _, item := range cases {
		width, height := fitSize(item.width, item.height, item.column, imageShare)
		if width != item.wantWidth || height != item.wantHeight {
			t.Errorf("fitSize(%d, %d, %d) = %d, %d", item.width, item.height, item.column, width, height)
		}
	}
}
