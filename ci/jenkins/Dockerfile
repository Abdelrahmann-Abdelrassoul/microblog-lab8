FROM jenkins/jenkins:lts-jdk21

USER root
# Python toolchain for the pipeline + SonarScanner CLI (uses the image's Java 21)
ARG SCANNER_VERSION=6.2.1.4610
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv python3-pip unzip curl \
 && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL -o /tmp/scanner.zip \
      https://binaries.sonarsource.com/Distribution/sonar-scanner-cli/sonar-scanner-cli-${SCANNER_VERSION}.zip \
 && unzip -q /tmp/scanner.zip -d /opt \
 && ln -s /opt/sonar-scanner-${SCANNER_VERSION}/bin/sonar-scanner /usr/local/bin/sonar-scanner \
 && rm /tmp/scanner.zip
# microblog pins packages without Python 3.13 wheels -> provide Python 3.11 for the pipeline
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
RUN UV_PYTHON_INSTALL_DIR=/opt/uv-python uv python install 3.11 \
 && ln -s "$(UV_PYTHON_INSTALL_DIR=/opt/uv-python uv python find 3.11)" /usr/local/bin/python3.11 \
 && python3.11 --version
USER jenkins

COPY --chown=jenkins:jenkins plugins.txt /usr/share/jenkins/ref/plugins.txt
RUN jenkins-plugin-cli --plugin-file /usr/share/jenkins/ref/plugins.txt

COPY --chown=jenkins:jenkins casc.yaml /usr/share/jenkins/casc.yaml
COPY --chown=jenkins:jenkins init.groovy.d/ /usr/share/jenkins/ref/init.groovy.d/
ENV CASC_JENKINS_CONFIG=/usr/share/jenkins/casc.yaml \
    JAVA_OPTS="-Djenkins.install.runSetupWizard=false -Dhudson.security.ExtendedReadPermission=true"
