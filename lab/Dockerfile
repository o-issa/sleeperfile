# A small Linux with the commands we want to watch.
# tcc is a tiny C compiler: enough to build the finder, and 50 MB less than gcc.
FROM alpine:3.22
RUN apk add --no-cache bash strace git make tcc tcc-libs musl-dev nodejs npm
RUN apk add --no-cache tcc-libs-static
ENV CC=tcc
RUN adduser -D lab
USER lab
WORKDIR /home/lab
