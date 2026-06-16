-include .env

FUNCTION_NAME ?= eve-kills-bot
REGION        ?= us-east-1
RUNTIME        = python3.12
HANDLER        = handler.lambda_handler
ROLE_NAME      = $(FUNCTION_NAME)-role
ZIP            = $(FUNCTION_NAME).zip

# ------------------------------------------------------------------
# build: create deployable zip (source + pip dependencies)
# ------------------------------------------------------------------
.PHONY: build
build:
	rm -rf .build $(ZIP)
	pip install -r requirements.txt -t .build --quiet \
		--platform manylinux2014_x86_64 --only-binary=:all: --python-version 3.12
	cp handler.py discord_verifier.py esi_client.py discord_client.py kill_formatter.py .build/
	cd .build && zip -rq ../$(ZIP) . --exclude "*.pyc" --exclude "__pycache__/*"
	rm -rf .build
	@echo "Built $(ZIP)"

# ------------------------------------------------------------------
# create: first-time setup — IAM role, Lambda, API Gateway HTTP API
#
# Usage: make create DISCORD_PUBLIC_KEY=<key> DISCORD_APP_ID=<id>
# ------------------------------------------------------------------
.PHONY: create
create: build
	@test -n "$(DISCORD_PUBLIC_KEY)" || { echo "Error: DISCORD_PUBLIC_KEY is not set"; exit 1; }
	@test -n "$(DISCORD_APP_ID)" || { echo "Error: DISCORD_APP_ID is not set"; exit 1; }
	@echo "--- Creating IAM role $(ROLE_NAME) ---"
	aws iam create-role \
		--role-name $(ROLE_NAME) \
		--assume-role-policy-document \
		  '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
		--region $(REGION) \
		--output text --query 'Role.Arn'
	aws iam attach-role-policy \
		--role-name $(ROLE_NAME) \
		--policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
	@echo "Waiting for IAM role to propagate..."
	sleep 10
	@echo "--- Creating Lambda function ---"
	aws lambda create-function \
		--function-name $(FUNCTION_NAME) \
		--runtime $(RUNTIME) \
		--handler $(HANDLER) \
		--role $$(aws iam get-role --role-name $(ROLE_NAME) --query 'Role.Arn' --output text) \
		--zip-file fileb://$(ZIP) \
		--environment "Variables={DISCORD_PUBLIC_KEY=$(DISCORD_PUBLIC_KEY),DISCORD_APP_ID=$(DISCORD_APP_ID)}" \
		--region $(REGION) \
		--output text --query 'FunctionArn'
	@echo "--- Granting Lambda permission to invoke itself (needed for async path) ---"
	@LAMBDA_ARN=$$(aws lambda get-function \
		--function-name $(FUNCTION_NAME) \
		--region $(REGION) \
		--query 'Configuration.FunctionArn' --output text); \
	aws iam put-role-policy \
		--role-name $(ROLE_NAME) \
		--policy-name self-invoke \
		--policy-document \
		  "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Action\":\"lambda:InvokeFunction\",\"Resource\":\"$$LAMBDA_ARN\"}]}"
	@$(MAKE) apigw

# ------------------------------------------------------------------
# apigw: wire up API Gateway HTTP API to an existing Lambda
#        Run this on existing deployments migrating from Function URL
# ------------------------------------------------------------------
.PHONY: apigw
apigw:
	@echo "--- Creating API Gateway HTTP API ---"
	@LAMBDA_ARN=$$(aws lambda get-function \
		--function-name $(FUNCTION_NAME) \
		--region $(REGION) \
		--query 'Configuration.FunctionArn' --output text); \
	API_ID=$$(aws apigatewayv2 create-api \
		--name $(FUNCTION_NAME) \
		--protocol-type HTTP \
		--region $(REGION) \
		--output text --query 'ApiId'); \
	INTEGRATION_ID=$$(aws apigatewayv2 create-integration \
		--api-id $$API_ID \
		--integration-type AWS_PROXY \
		--integration-uri $$LAMBDA_ARN \
		--payload-format-version 2.0 \
		--region $(REGION) \
		--output text --query 'IntegrationId'); \
	aws apigatewayv2 create-route \
		--api-id $$API_ID \
		--route-key "POST /" \
		--target integrations/$$INTEGRATION_ID \
		--region $(REGION) > /dev/null; \
	aws apigatewayv2 create-stage \
		--api-id $$API_ID \
		--stage-name '$$default' \
		--auto-deploy \
		--region $(REGION) > /dev/null; \
	ACCOUNT_ID=$$(aws sts get-caller-identity --query Account --output text); \
	aws lambda add-permission \
		--function-name $(FUNCTION_NAME) \
		--statement-id APIGatewayInvoke \
		--action lambda:InvokeFunction \
		--principal apigateway.amazonaws.com \
		--source-arn "arn:aws:execute-api:$(REGION):$$ACCOUNT_ID:$$API_ID/*/*" \
		--region $(REGION) > /dev/null; \
	echo ""; \
	echo "=== Done. Paste this URL into Discord Developer Portal > Interactions Endpoint URL: ==="; \
	echo "https://$$API_ID.execute-api.$(REGION).amazonaws.com/"

# ------------------------------------------------------------------
# update: redeploy code + environment to an existing Lambda
#
# Usage: make update DISCORD_PUBLIC_KEY=<key> DISCORD_APP_ID=<id>
# ------------------------------------------------------------------
.PHONY: update
update: build
	@test -n "$(DISCORD_PUBLIC_KEY)" || { echo "Error: DISCORD_PUBLIC_KEY is not set"; exit 1; }
	@test -n "$(DISCORD_APP_ID)" || { echo "Error: DISCORD_APP_ID is not set"; exit 1; }
	aws lambda update-function-code \
		--function-name $(FUNCTION_NAME) \
		--zip-file fileb://$(ZIP) \
		--region $(REGION) \
		--output text --query 'FunctionArn'
	aws lambda wait function-updated \
		--function-name $(FUNCTION_NAME) \
		--region $(REGION)
	aws lambda update-function-configuration \
		--function-name $(FUNCTION_NAME) \
		--environment "Variables={DISCORD_PUBLIC_KEY=$(DISCORD_PUBLIC_KEY),DISCORD_APP_ID=$(DISCORD_APP_ID)}" \
		--region $(REGION) \
		--output text --query 'FunctionArn'
	@echo "Updated $(FUNCTION_NAME)"

# ------------------------------------------------------------------
# register: register the /kills slash command with Discord (run once)
#
# Usage: make register DISCORD_APP_ID=<id> DISCORD_BOT_TOKEN=<token>
# ------------------------------------------------------------------
.PHONY: register
register:
	@test -n "$(DISCORD_APP_ID)" || { echo "Error: DISCORD_APP_ID is not set"; exit 1; }
	@test -n "$(DISCORD_BOT_TOKEN)" || { echo "Error: DISCORD_BOT_TOKEN is not set"; exit 1; }
	DISCORD_APP_ID=$(DISCORD_APP_ID) DISCORD_BOT_TOKEN=$(DISCORD_BOT_TOKEN) python register_command.py

# ------------------------------------------------------------------
# url: print the API Gateway invoke URL
# ------------------------------------------------------------------
.PHONY: url
url:
	@API_ID=$$(aws apigatewayv2 get-apis \
		--region $(REGION) \
		--query "Items[?Name=='$(FUNCTION_NAME)'].ApiId | [0]" \
		--output text); \
	echo "https://$$API_ID.execute-api.$(REGION).amazonaws.com/"

# ------------------------------------------------------------------
# clean: remove build artifacts
# ------------------------------------------------------------------
.PHONY: clean
clean:
	rm -rf .build $(ZIP)
