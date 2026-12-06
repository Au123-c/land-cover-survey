# syntax=docker/dockerfile:1
# 国内构建加速：Maven Central 直连只有 ~3 KB/s，阿里云镜像 ~500 KB/s 起
# 需要切回官方源：docker build --build-arg MAVEN_MIRROR=repo.maven.apache.org
# 注意镜像地址是 maven.aliyun.com（maven.aliyun.com/repository/public），
# 不是 mirrors.aliyun.com/repository/public —— 后者对 Maven 路径返回 404。

FROM maven:3.9-eclipse-temurin-17 AS build
ARG MAVEN_MIRROR=maven.aliyun.com
WORKDIR /build
COPY pom.xml ./
COPY src ./src
RUN mkdir -p /root/.m2 && \
    if [ -n "${MAVEN_MIRROR}" ]; then \
        printf '<settings><mirrors><mirror><id>cn</id><mirrorOf>central</mirrorOf><url>https://%s/repository/public/</url></mirror></mirrors></settings>' "${MAVEN_MIRROR}" > /root/.m2/settings.xml; \
    fi && \
    mvn -B -q package -DskipTests

FROM eclipse-temurin:17-jre
WORKDIR /app
ENV JAVA_OPTS="-XX:MaxRAMPercentage=75 -Djava.awt.headless=true"
COPY --from=build /build/target/lailcs-backend.jar /app/app.jar
RUN mkdir -p /data/uploads /data/previews /data/results /data/reports
EXPOSE 8000
# "$@" 让 compose 的 command 附加参数（如 --spring.profiles.active=worker）真正传给 java；
# 少了它，java 只会看到 $0/$1，worker 会退化成再起一个 Web 进程占 8000 端口。
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar /app/app.jar \"$@\"", "lailcs"]
