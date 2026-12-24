FROM golang:1.27-trixie AS build

ENV CGO_ENABLED=1

RUN --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
	apt-get update \
	&& apt-get install -y --no-install-recommends \
		gcc \
		gobject-introspection \
		libadwaita-1-dev \
		libgirepository1.0-dev \
		libgtk-4-dev \
		pkg-config

WORKDIR /src

COPY go.mod go.sum ./
RUN go mod download

COPY . ./

RUN --mount=type=cache,target=/root/.cache/go-build \
	mkdir -p /out \
	&& test -z "$(gofmt -l cmd internal)" \
	&& go vet ./... \
	&& go test ./... \
	&& go build -ldflags="-s -w" -o /out/trackr ./cmd/trackr

FROM scratch AS export
COPY --from=build /out/trackr /trackr
